"""Prepare blinded CORe50 RGB previews and score frozen object probes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
from http.client import HTTPException
from io import BytesIO, RawIOBase
import json
from pathlib import Path
import re
import runpy
import subprocess
from time import sleep
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

from PIL import Image, ImageDraw, ImageFont


UNIT = Path(__file__).resolve().parent
READINESS = runpy.run_path(str(UNIT.parent / "0002-core50-readiness" / "run.py"))
PROTOCOL_COMMIT = "5c4eda7914da10c0560075d9cd4661b1e5ffcf36"
CASES = dict(zip("DAFBEC", ((session, obj) for session in (3, 7, 10) for obj in (21, 41))))
LABELS = ("object", "hand", "background")
SIZE = 128
SCALE = 4
CELL_WIDTH, CELL_HEIGHT = 568, 576
COMMAND = "python research/units/0003-core50-object-probes/run.py"
BLOCK_SIZE = READINESS["BLOCK_SIZE"]


class RangeArchive(RawIOBase):
    """Seekable official archive with bounded, verified HTTP range reads."""

    def __init__(self, url):
        self.url = url
        self.position = 0
        self.size = None
        self.tail, self.size = self.fetch(None, 65_557)
        self.workers = ThreadPoolExecutor(max_workers=6)

    def fetch(self, start, end):
        span_header = f"bytes={start}-{end}" if start is not None else f"bytes=-{end}"
        request = Request(self.url, headers={"Range": span_header, "Accept-Encoding": "identity"})
        for attempt in range(3):
            try:
                with urlopen(request, timeout=15) as response:
                    span = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
                    if response.status != 206 or not span:
                        raise ValueError(f"server did not honor range {span_header}")
                    first, last, total = map(int, span.groups())
                    expected = (start, end) if start is not None else (max(0, total - end), total - 1)
                    if (first, last) != expected:
                        raise ValueError(f"server returned the wrong bytes for {span_header}")
                    if total <= last or (self.size is not None and total != self.size):
                        raise ValueError("archive length changed during range reads")
                    payload = response.read(last - first + 1)
                    if len(payload) != last - first + 1:
                        raise OSError(f"incomplete range {span_header}")
                    return payload, total
            except (OSError, HTTPException):
                if attempt == 2:
                    raise
                sleep(attempt)

    def block(self, span):
        return self.fetch(*span)[0]

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        position = (0, self.position, self.size)[whence] + offset
        if position < 0:
            raise OSError("negative archive seek")
        self.position = position
        return position

    def read(self, size=-1):
        start = self.position
        end = self.size if size < 0 else min(start + size, self.size)
        if end <= start:
            return b""
        if end - start > 64 * BLOCK_SIZE:
            raise ValueError("unexpectedly large ZIP directory or member read")
        border = self.size - len(self.tail)
        remote_end = min(end, border)
        spans = [(offset, min(offset + BLOCK_SIZE, remote_end) - 1) for offset in range(start, remote_end, BLOCK_SIZE)]
        payload = b"".join(self.workers.map(self.block, spans))
        if end > border:
            payload += self.tail[max(0, start - border):end - border]
        self.position = end
        return payload


    def close(self):
        if hasattr(self, "workers"):
            self.workers.shutdown()
        super().close()


def write_json(path, obj):
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes((json.dumps(obj, indent=2, allow_nan=False) + "\n").encode("utf-8"))
    temporary.replace(path)


def select_frame(rgb, depth):
    return min((frame for frame in rgb.keys() & depth.keys() if frame >= 50), default=None)


def decode_png(payload):
    with Image.open(BytesIO(payload), formats=["PNG"]) as image:
        return image.size, image.mode, image.copy() if image.size == (SIZE, SIZE) else None


def read_asset(archive, name, path):
    entry = archive.getinfo(name)
    if not 0 < entry.file_size <= READINESS["BLOCK_SIZE"]:
        raise ValueError(f"unexpected PNG size: {name} ({entry.file_size} bytes)")
    payload = archive.read(entry)
    (width, height), mode, image = decode_png(payload)
    path.write_bytes(payload)
    return {
        "member": name,
        "filename_frame_id": READINESS["MEMBER"].fullmatch(name)[6],
        "width": width,
        "height": height,
        "mode": mode,
        "bytes": len(payload),
        "sha256": sha256(payload).hexdigest(),
    }, image


def rgb_sheet(images, path):
    sheet = Image.new("RGB", (CELL_WIDTH * 3, CELL_HEIGHT * 2), "#f4f4f4")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=13)
    title_font = ImageFont.load_default(size=23)
    for index, case in enumerate(sorted(CASES)):
        x = 42 + index % 3 * CELL_WIDTH
        y = 56 + index // 3 * CELL_HEIGHT
        draw.text((x, y - 31), case, font=title_font, fill="black", anchor="lb")
        if images.get(case) is None:
            draw.text((x + 12, y + 12), "RGB frame unavailable", font=font, fill="black")
        else:
            sheet.paste(images[case].convert("RGB").resize((SIZE * SCALE,) * 2, Image.Resampling.NEAREST), (x, y))
        for coordinate in (*range(0, SIZE, 8), SIZE - 1):
            offset = coordinate * SCALE + SCALE // 2
            draw.line((x + offset, y - 5, x + offset, y - 1), fill="black")
            draw.line((x - 5, y + offset, x - 1, y + offset), fill="black")
            draw.text((x + offset, y - 7), str(coordinate), font=font, fill="black", anchor="mb")
            draw.text((x - 8, y + offset), str(coordinate), font=font, fill="black", anchor="rm")
    sheet.save(path, format="PNG")


def publish_sheet(scratch, previews):
    sheet = scratch / "rgb-contact-sheet.png"
    rgb_sheet(previews, sheet)
    print(f"RGB-only contact sheet: {sheet.resolve()}")
    print("Panel image origins (x,y), at 4x: A=(42,56) B=(610,56) C=(1178,56) D=(42,632) E=(610,632) F=(1178,632)")
    return 0


def read_manifest(scratch):
    manifest = json.loads((scratch / "manifest.json").read_bytes())
    rows = manifest["cases"]
    if manifest["protocol_commit"] != PROTOCOL_COMMIT or rows.keys() != CASES.keys():
        raise ValueError("scratch manifest does not describe the frozen six cases")
    for case, row in rows.items():
        if (row["session"], row["object"]) != CASES[case]:
            raise ValueError(f"{case}: prepared source differs from the frozen opaque ID assignment")
    return manifest


def load_prepared_asset(scratch, case, kind, expected):
    path = scratch / f"{case}-{kind}.png"
    size = path.stat().st_size
    if not 0 < size <= BLOCK_SIZE or size != expected["bytes"]:
        raise ValueError(f"{case}/{kind}: prepared size disagrees with manifest")
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != expected["sha256"]:
        raise ValueError(f"{case}/{kind}: prepared SHA-256 disagrees with manifest")
    dimensions, mode, image = decode_png(payload)
    if dimensions != (expected["width"], expected["height"]) or mode != expected["mode"]:
        raise ValueError(f"{case}/{kind}: prepared PNG metadata disagrees with manifest")
    return image


def prepare(scratch):
    scratch.mkdir(parents=True, exist_ok=True)
    if (scratch / "manifest.json").is_file():
        rows = read_manifest(scratch)["cases"]
        previews = {case: load_prepared_asset(scratch, case, "rgb", row["rgb"])
                    for case, row in rows.items() if row["rgb"] is not None}
        return publish_sheet(scratch, previews)

    sources = READINESS["ARCHIVES"]
    manifest = {"protocol_commit": PROTOCOL_COMMIT, "archives": {}, "cases": {}}
    previews = {}
    step = "open official archives"
    try:
        with ExitStack() as stack:
            archives = {}
            files = {}
            indexes = {}
            for kind, (url, prefix) in sources.items():
                step = f"access {kind} archive"
                files[kind] = stack.enter_context(RangeArchive(url))
            step = "read official archive directories"
            with ThreadPoolExecutor(max_workers=2) as pool:
                for kind, archive in zip(sources, pool.map(ZipFile, files.values())):
                    archives[kind] = stack.enter_context(archive)
            for kind, (url, prefix) in sources.items():
                archive = archives[kind]
                indexes[kind] = READINESS["frame_index"](archive.namelist(), prefix)
                manifest["archives"][kind] = {"url": url, **READINESS["archive_identity"](files[kind], archive)}

            for case, key in CASES.items():
                frame = select_frame(indexes["rgb"][key], indexes["depth"][key])
                row = {"session": key[0], "object": key[1], "frame_id": frame, "rgb": None, "depth": None}
                for kind in sources:
                    if frame is None:
                        break
                    step = f"read {kind} member for panel {case}"
                    row[kind], image = read_asset(archives[kind], indexes[kind][key][frame], scratch / f"{case}-{kind}.png")
                    if kind == "rgb":
                        previews[case] = image
                manifest["cases"][case] = row
    except (BadZipFile, EOFError, HTTPException, OSError, ValueError) as error:
        checkpoint = {"step": step, "type": type(error).__name__, "message": str(error)}
        result = UNIT / "result.json"
        if not result.is_file() or json.loads(result.read_bytes()).get("status") == "pending":
            write_json(result, {**manifest, "status": "pending", "error": checkpoint})
        print("PENDING " + json.dumps(checkpoint))
        return 1

    write_json(scratch / "manifest.json", manifest)
    return publish_sheet(scratch, previews)


def committed_probes():
    root = UNIT.parents[2]
    path = UNIT / "probes.json"
    relative = path.relative_to(root).as_posix()
    command = ["git", "log", "-1", "--format=%H", "--", relative]
    commit = subprocess.check_output(command, cwd=root, text=True).strip()
    if not commit or commit == PROTOCOL_COMMIT:
        raise ValueError("probes.json must be committed after the frozen protocol before scoring")
    if subprocess.run(["git", "merge-base", "--is-ancestor", PROTOCOL_COMMIT, commit], cwd=root).returncode:
        raise ValueError("probe commit does not descend from the frozen protocol")
    payload = subprocess.check_output(["git", "show", f"HEAD:{relative}"], cwd=root)
    if path.read_bytes().replace(b"\r\n", b"\n") != payload.replace(b"\r\n", b"\n"):
        raise ValueError("working probes.json differs from the committed annotations")
    return payload, commit


def validate_annotation(case, annotation):
    if not isinstance(annotation, dict) or set(annotation) - {*LABELS, "notes"}:
        raise ValueError(f"{case}: expected object, hand, background, and optional notes fields")
    notes = annotation.get("notes", "")
    if not isinstance(notes, str):
        raise ValueError(f"{case}: notes must be text")
    seen = set()
    for label in LABELS:
        points = annotation.get(label)
        if not isinstance(points, list) or len(points) > 3:
            raise ValueError(f"{case}/{label}: expected zero to three points")
        if len(points) < 3 and not notes.strip():
            raise ValueError(f"{case}/{label}: short annotation requires a reason in notes")
        earlier = []
        for point in points:
            if not isinstance(point, list) or len(point) != 2 or any(type(n) is not int or not 0 <= n < SIZE for n in point):
                raise ValueError(f"{case}/{label}: expected integer (x,y) inside the 128x128 frame")
            x, y = point
            if (x, y) in seen:
                raise ValueError(f"{case}: repeated point {point}")
            if any(max(abs(x - px), abs(y - py)) < 8 for px, py in earlier):
                raise ValueError(f"{case}/{label}: points must be at least eight pixels apart in Chebyshev distance")
            earlier.append((x, y))
            seen.add((x, y))


def verify_assets(scratch, case, row):
    frame = row["frame_id"]
    if frame is None and row["rgb"] is None and row["depth"] is None:
        return None
    if type(frame) is not int or frame < 50:
        raise ValueError(f"{case}: invalid prepared frame ID")
    images = {}
    for kind, (_, prefix) in READINESS["ARCHIVES"].items():
        expected = row[kind]
        member = READINESS["MEMBER"].fullmatch(expected["member"])
        if (not member or member[3] != prefix or int(member[6]) != frame
                or member[6] != expected["filename_frame_id"]
                or (int(member[1]), int(member[2])) != CASES[case]
                or (int(member[4]), int(member[5])) != CASES[case]):
            raise ValueError(f"{case}/{kind}: prepared source filename disagrees with the frame")
        images[kind] = load_prepared_asset(scratch, case, kind, expected)
    return images["depth"] if images["rgb"] is not None else None


def score_points(annotation, depth):
    stats, mask = READINESS["evaluate_mask"](depth) if depth is not None else (None, None)
    valid_pair = stats is not None and stats["valid_pixels"] > 0
    full = all(len(annotation[label]) == 3 for label in LABELS)
    decisions = {
        label: [{"x": x, "y": y, "kept": bool(mask[y, x]) if valid_pair else None} for x, y in annotation[label]]
        for label in LABELS
    }
    counts = {}
    for label, points in decisions.items():
        counts[label] = {
            "annotated": len(points),
            "retained": sum(point["kept"] is True for point in points),
            "rejected": sum(point["kept"] is False for point in points),
        }
    passed = (valid_pair and full and counts["object"]["retained"] >= 2
              and counts["hand"]["rejected"] >= 2 and counts["background"]["rejected"] >= 2)
    return {
        "valid_pair": valid_pair,
        "fully_annotated": full,
        "threshold": stats["threshold"] if stats else None,
        "valid_depth_pixels": stats["valid_pixels"] if stats else None,
        "mask_sha256": stats["mask_sha256"] if stats else None,
        "notes": annotation.get("notes", ""),
        "points": decisions,
        "retention": counts,
        "frame_pass": passed,
    }


def score(scratch):
    payload, commit = committed_probes()
    annotations = json.loads(payload)["probes"]
    if not isinstance(annotations, dict) or annotations.keys() != CASES.keys():
        raise ValueError("probes.json must annotate each opaque panel A–F")
    for case, annotation in annotations.items():
        validate_annotation(case, annotation)

    manifest = read_manifest(scratch)
    rows = manifest["cases"]
    cases = {}
    for case in sorted(CASES):
        row = rows[case]
        depth = verify_assets(scratch, case, row)
        cases[case] = {**row, **score_points(annotations[case], depth)}

    totals = {label: {stat: sum(row["retention"][label][stat] for row in cases.values())
                      for stat in ("annotated", "retained", "rejected")} for label in LABELS}
    summary = {
        "matched_frames": sum(row["valid_pair"] for row in cases.values()),
        "fully_annotated_frames": sum(row["fully_annotated"] for row in cases.values()),
        "passing_frames": sum(row["frame_pass"] for row in cases.values()),
    }
    advance = summary["matched_frames"] == 6 and summary["fully_annotated_frames"] == 6 and summary["passing_frames"] >= 5
    report = {
        "schema_version": 1,
        "protocol_commit": PROTOCOL_COMMIT,
        "status": "measured",
        "probes_commit": commit,
        "probe_manifest_sha256": sha256(payload).hexdigest(),
        "commands": {"prepare": COMMAND + " --prepare <scratch>", "score": COMMAND + " --score <scratch>",
                     "self_check": COMMAND + " --self-check"},
        "archives": manifest["archives"],
        "conventions": {
            "matched_frames": "Matched RGB/depth members with 128x128 dimensions and at least one alpha-valid depth pixel",
            "depth_mask": "Unit 0002, grayscale at or above the linear 80th percentile among pixels with alpha > 0",
            "coordinates": "Zero-based (x, y), sampled as mask[y, x]",
        },
        "cases": cases,
        "retention_totals": totals,
        "summary": summary,
        "decision": "advance" if advance else "revise",
    }
    write_json(UNIT / "result.json", report)
    print("Wrote result.json")
    print(json.dumps(summary, sort_keys=True))
    print(json.dumps(totals, sort_keys=True))
    print(f"Decision: {report['decision']}")
    return 0


def self_check():
    assert select_frame({4: "", 51: "", 100: "", 53: ""}, {4: "", 50: "", 100: "", 53: ""}) == 53
    assert select_frame({49: ""}, {49: ""}) is None
    points = {"object": [[24, 16], [24, 24], [24, 32]],
              "hand": [[80, 72], [80, 80], [80, 88]],
              "background": [[8, 8], [8, 16], [8, 24]]}
    validate_annotation("A", points)
    rgba = Image.new("RGBA", (SIZE, SIZE), (10, 10, 10, 255))
    rgba.paste((180, 180, 180, 255), (16, 0, 80, 64))
    scores = score_points(points, rgba)
    assert scores["threshold"] == 180 and scores["frame_pass"]
    assert scores["retention"]["object"]["retained"] == 3
    short = {**points, "background": [], "notes": "Ambiguous region"}
    validate_annotation("A", short)
    assert not score_points(short, rgba)["frame_pass"]
    assert not score_points(points, None)["frame_pass"]
    assert not score_points(points, Image.new("RGBA", (SIZE, SIZE)))["frame_pass"]
    invalid_separation = {**points, "object": [[24, 16], [30, 20], [24, 32]]}
    for invalid in (invalid_separation, {**short, "notes": ""}):
        try:
            validate_annotation("A", invalid)
        except ValueError:
            continue
        raise AssertionError("invalid probe annotations accepted")
    print("PASS numeric matching, probe validation, and RGB-depth mask scoring")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", type=Path)
    mode.add_argument("--score", type=Path)
    mode.add_argument("--self-check", action="store_true")
    args = parser.parse_args()
    try:
        if args.prepare:
            return prepare(args.prepare)
        if args.score:
            return score(args.score)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"FAIL {error}")
        return 1
    self_check()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
