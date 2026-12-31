"""Blinded, paired visible-surface annotations on four frozen CORe50 frames."""

import argparse
import json
import runpy
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont

UNIT = Path(__file__).resolve().parent
ROOT = UNIT.parents[2]
FROZEN = "c16a712ed344c5a7fb3370b721569d473c6ec071"
CASES = dict(zip("ABCD", ((s, o) for s in (6, 11) for o in (23, 43))))
PRIOR = runpy.run_path(str(UNIT.parent / "0003-core50-object-probes" / "run.py"))
READY = PRIOR["READINESS"]
SOURCES = READY["ARCHIVES"]
LABELS = PRIOR["LABELS"]
write_json = PRIOR["write_json"]


def index(archive, prefix):
    selected = {key: {} for key in CASES.values()}
    for name in archive.namelist():
        match = READY["MEMBER"].fullmatch(name)
        if not match or match[3] != prefix:
            continue
        key = (int(match[1]), int(match[2]))
        if key in selected:
            frame = int(match[6])
            if key != (int(match[4]), int(match[5])) or frame in selected[key]:
                raise ValueError(f"inconsistent or duplicate frame: {name}")
            selected[key][frame] = name
    return selected


def acquire(scratch):
    manifest = {"protocol_commit": FROZEN, "archives": {}, "cases": {}}
    with ExitStack() as stack, ThreadPoolExecutor(max_workers=2) as pool:
        streams = {k: stack.enter_context(PRIOR["RangeArchive"](url)) for k, (url, _) in SOURCES.items()}
        archives = dict(zip(streams, (stack.enter_context(z) for z in pool.map(ZipFile, streams.values()))))
        indexes = {}
        for k, archive in archives.items():
            url, prefix = SOURCES[k]
            indexes[k] = index(archive, prefix)
            manifest["archives"][k] = {"url": url, **READY["archive_identity"](streams[k], archive)}
        for panel, key in CASES.items():
            frame = PRIOR["select_frame"](indexes["rgb"][key], indexes["depth"][key])
            row = {"session": key[0], "object": key[1], "frame_id": frame, "rgb": None, "depth": None}
            if frame is not None:
                for kind, archive in archives.items():
                    row[kind], _ = PRIOR["read_asset"](
                        archive, indexes[kind][key][frame], scratch / f"{panel}-{kind}.png"
                    )
            manifest["cases"][panel] = row
    write_json(scratch / "manifest.json", manifest)


def assets(scratch, *, rgb_only=False):
    manifest = json.loads((scratch / "manifest.json").read_bytes())
    images = {}
    if manifest["protocol_commit"] != FROZEN or set(manifest["cases"]) != set(CASES):
        raise ValueError("wrong manifest for frozen unit")
    for kind, (url, _) in SOURCES.items():
        if manifest["archives"][kind]["url"] != url:
            raise ValueError("wrong archive")
    for panel, key in CASES.items():
        row = manifest["cases"][panel]
        frame = row["frame_id"]
        if key != (row["session"], row["object"]) or (frame is not None and frame < 50):
            raise ValueError("wrong panel or frame")
        valid = frame is not None
        for kind, (_, prefix) in SOURCES.items():
            member = row[kind]
            if member is None:
                valid = False
                continue
            m = READY["MEMBER"].fullmatch(member["member"])
            if (
                not m
                or m[3] != prefix
                or tuple(map(int, (m[1], m[2], m[4], m[5], m[6]))) != (*key, *key, frame)
            ):
                raise ValueError("member does not match selected frame")
            if rgb_only and kind == "depth":
                valid = valid and (member["width"], member["height"]) == (128, 128)
                continue
            im = PRIOR["load_prepared_asset"](scratch, panel, kind, member)
            valid = valid and im is not None and (kind != "rgb" or im.mode == "RGB")
            if kind == "rgb":
                rgb = im
        if valid:
            images[panel] = rgb
    return manifest, images


def origin(panel):
    n = "ABCD".index(panel)
    return 42 + n % 2 * 568, 56 + n // 2 * 576


def make_sheet(images):
    sheet = Image.new("RGB", (1136, 1152), "white")
    draw = ImageDraw.Draw(sheet)
    for panel in CASES:
        x, y = origin(panel)
        draw.text((x, y - 50), panel, fill="black", font=ImageFont.load_default(size=22))
        if panel in images:
            sheet.paste(images[panel].resize((512, 512), Image.Resampling.NEAREST), (x, y))
        else:
            draw.text((x, y), "Frame unavailable", fill="black")
        for t in (*range(0, 128, 8), 127):
            off = 4 * t + 2
            draw.text((x + off, y - 6), str(t), fill="black", anchor="mb")
            draw.text((x - 6, y + off), str(t), fill="black", anchor="rm")
            draw.line((x + off, y - 4, x + off, y - 1), fill="black")
            draw.line((x - 4, y + off, x - 1, y + off), fill="black")
    return sheet


def prepare(scratch):
    scratch.mkdir(parents=True, exist_ok=True)
    if not (scratch / "manifest.json").exists():
        acquire(scratch)
    _, images = assets(scratch)
    path = scratch / "rgb-contact-sheet.png"
    make_sheet(images).save(path)
    print(f"Matched {len(images)} frames. RGB-only sheet: {path.resolve()}")


def committed(filename, ancestor):
    path = UNIT / filename
    relative = path.relative_to(ROOT).as_posix()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)

    commit = git("log", "-1", "--format=%H", "--", relative).decode().strip()
    if not commit or commit == ancestor:
        raise ValueError(f"{filename} needs a separate commit after {ancestor}")
    git("merge-base", "--is-ancestor", ancestor, commit)
    payload = git("show", f"HEAD:{relative}")
    if path.read_bytes().replace(b"\r\n", b"\n") != payload.replace(b"\r\n", b"\n"):
        raise ValueError(f"{filename} differs from its committed contents")
    return json.loads(payload), commit, sha256(payload).hexdigest()


def nominations(document):
    probes = document["probes"]
    if set(probes) != set(CASES):
        raise ValueError("expected panels A through D")
    lead = {}
    for panel in CASES:
        PRIOR["validate_annotation"](panel, probes[panel])
        for label in LABELS:
            for x, y in probes[panel][label]:
                lead[panel, x, y] = label
    return lead


def blind_map(lead):
    def order(point):
        return sha256(f"{FROZEN}/{point[0]}/{point[1]}/{point[2]}".encode()).digest()

    return {
        f"P{i:03d}": {"panel": p, "x": x, "y": y} for i, (p, x, y) in enumerate(sorted(lead, key=order), 1)
    }


def marked_sheet(images, mapping):
    sheet = make_sheet(images)
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=14)
    for panel in CASES:
        ox, oy = origin(panel)
        centers = {
            pid: (ox + row["x"] * 4 + 2, oy + row["y"] * 4 + 2)
            for pid, row in mapping.items()
            if row["panel"] == panel
        }
        occupied = [(x - 7, y - 7, x + 7, y + 7) for x, y in centers.values()]
        for pid, (x, y) in centers.items():
            for radius, color in ((6, "black"), (5, "white")):
                draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=color)
            for distance in (8, 16, 24, 36, 52, 72):
                found = False
                for dx, dy in ((1, -1), (1, 1), (-1, -1), (-1, 1), (0, -1), (0, 1)):
                    left = x + dx * distance - (38 if dx < 0 else 19 if dx == 0 else 0)
                    top = y + dy * distance - (17 if dy < 0 else 0)
                    right, bottom = left + 38, top + 17
                    if not (ox <= left <= right < ox + 512 and oy <= top <= bottom < oy + 512):
                        continue
                    if any(left <= r and right >= l and top <= b and bottom >= t for l, t, r, b in occupied):
                        continue
                    found = True
                    break
                if found:
                    break
            else:
                raise ValueError(f"could not place label for {pid}")
            # Connect displaced labels while keeping every marked center unobscured.
            target = (min(max(x, left), right), min(max(y, top), bottom))
            overlay = Image.new("RGBA", sheet.size)
            pointer = ImageDraw.Draw(overlay)
            pointer.line(((x, y), target), fill="black", width=3)
            pointer.line(((x, y), target), fill="white", width=1)
            for cx, cy in centers.values():
                pointer.rectangle((cx - 7, cy - 7, cx + 7, cy + 7), fill=(0, 0, 0, 0))
            for box in occupied[len(centers) :]:
                pointer.rectangle(box, fill=(0, 0, 0, 0))
            sheet.paste(overlay, mask=overlay.getchannel("A"))
            draw.rectangle((left, top, right, bottom), fill="black", outline="white")
            draw.text(((left + right) // 2, (top + bottom) // 2), pid, font=font, fill="white", anchor="mm")
            occupied.append((left, top, right, bottom))
    return sheet


def review_sheet(scratch):
    probes, _, _ = committed("probes.json", FROZEN)
    _, images = assets(scratch, rgb_only=True)
    mapping = blind_map(nominations(probes))
    path = scratch / "review-sheet.png"
    marked_sheet(images, mapping).save(path)
    write_json(scratch / "point-map.json", mapping)
    print(f"Blinded reviewer sheet: {path.resolve()}")


def validate_labels(document, mapping):
    labels = document["labels"]
    if set(labels) != set(mapping) or any(v not in (*LABELS, "uncertain") for v in labels.values()):
        raise ValueError("review requires exactly one valid label for every nominated point ID")
    return labels


def agreement(lead, mapping, labels, images):
    cells = {p: {c: 0 for c in LABELS} for p in CASES}
    confusion = {c: {v: 0 for v in (*LABELS, "uncertain", "missing")} for c in LABELS}
    complete = 0
    points = []
    for pid, row in mapping.items():
        p = row["panel"]
        first = lead[p, row["x"], row["y"]]
        second = labels.get(pid, "missing")
        equal = first == second
        cells[p][first] += int(equal)
        confusion[first][second] += 1
        points.append({"id": pid, **row, "lead": first, "reviewer": second, "agrees": equal})
    for p in images:
        complete += all(
            sum(r["panel"] == p and r["lead"] == c and r["reviewer"] != "missing" for r in points) == 3
            for c in LABELS
        )
    counts = {c: sum(row[c] for row in cells.values()) for c in LABELS}
    summary = {
        "matched_frames": len(images),
        "complete_probe_sets": complete,
        "classified_points": sum(r["reviewer"] != "missing" for r in points),
        "exact_agreements": sum(counts.values()),
        **{f"{c}_agreements": n for c, n in counts.items()},
        "minimum_frame_class_agreements": min(min(row.values()) for row in cells.values()),
    }
    return {"points": points, "confusion": confusion, "frame_class_agreements": cells, "summary": summary}


def score(scratch):
    probes, pc, ph = committed("probes.json", FROZEN)
    review, rc, rh = committed("reviewer_labels.json", pc)
    manifest, images = assets(scratch)
    lead = nominations(probes)
    mapping = blind_map(lead)
    if json.loads((scratch / "point-map.json").read_bytes()) != mapping:
        raise ValueError("review mapping differs from frozen probe coordinates")
    labels = validate_labels(review, mapping)
    result = agreement(lead, mapping, labels, images)
    result.update(
        schema_version=1,
        protocol_commit=FROZEN,
        status="measured",
        probes_commit=pc,
        reviewer_labels_commit=rc,
        probe_manifest_sha256=ph,
        reviewer_labels_sha256=rh,
        archives=manifest["archives"],
        cases=manifest["cases"],
    )
    checks = json.loads((UNIT / "protocol.json").read_bytes())["checks"]
    operators = {"==": int.__eq__, ">=": int.__ge__}
    result["decision"] = (
        "advance"
        if all(operators[c["op"]](result["summary"][k], c["value"]) for k, c in checks.items())
        else "revise"
    )
    write_json(UNIT / "result.json", result)
    print(json.dumps(result["summary"], sort_keys=True))
    print(result["decision"])


def self_check():
    assert PRIOR["select_frame"]({48: 0, 51: 0, 54: 0}, {48: 0, 52: 0, 54: 0}) == 54
    assert PRIOR["select_frame"]({50: 0}, {51: 0}) is None
    lead = {(p, 12 * i + 4, 15 * j + 9): c for p in CASES for i, c in enumerate(LABELS) for j in range(3)}
    mapping = blind_map(lead)
    assert mapping == blind_map(dict.fromkeys(reversed(lead), "hidden"))
    assert all(set(r) == {"panel", "x", "y"} for r in mapping.values())
    labels = {pid: lead[r["panel"], r["x"], r["y"]] for pid, r in mapping.items()}
    assert validate_labels({"labels": labels}, mapping) == labels
    assert agreement(lead, mapping, labels, CASES)["summary"]["exact_agreements"] == 36
    images = {p: Image.new("RGB", (128, 128), "red") for p in CASES}
    sheet = marked_sheet(images, mapping)
    for r in mapping.values():
        ox, oy = origin(r["panel"])
        assert sheet.getpixel((ox + 4 * r["x"] + 2, oy + 4 * r["y"] + 2)) == (255, 0, 0)
    labels["P001"] = "uncertain"
    del labels["P002"]
    try:
        validate_labels({"labels": labels}, mapping)
    except ValueError:
        pass
    else:
        raise AssertionError("missing reviewer ID accepted")
    stats = agreement(lead, mapping, labels, CASES)["summary"]
    assert stats["exact_agreements"] == 34 and stats["classified_points"] == 35
    assert stats["complete_probe_sets"] == 3
    print("PASS matching, opaque mapping, open centers, and paired agreement")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    for arg in ("prepare", "review-sheet", "score"):
        group.add_argument("--" + arg, type=Path)
    group.add_argument("--self-check", action="store_true")
    args = parser.parse_args()
    if args.self_check:
        self_check()
    elif args.prepare:
        prepare(args.prepare)
    elif args.review_sheet:
        review_sheet(args.review_sheet)
    else:
        score(args.score)
