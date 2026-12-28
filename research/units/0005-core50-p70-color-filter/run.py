"""Prepare RGB-only CORe50 previews and compare two masks on frozen probes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
from http.client import HTTPException
import json
from pathlib import Path
import runpy
import subprocess
from zipfile import BadZipFile, ZipFile

import numpy as np
from PIL import Image


UNIT = Path(__file__).resolve().parent
PROTOCOL_COMMIT = "b11c4f20f4194d0feef117ba9c54bfcfc3b215af"
COMMAND = "python research/units/0005-core50-p70-color-filter/run.py"
PRIOR = runpy.run_path(str(UNIT.parent / "0003-core50-object-probes" / "run.py"))
READINESS = PRIOR["READINESS"]
SOURCES = READINESS["ARCHIVES"]
CASES = dict(zip("DAFBEC", ((session, obj) for session in (1, 5, 9) for obj in (24, 44))))
LABELS = PRIOR["LABELS"]
ARMS = {"p80_filtered": 80, "p70_filtered": 70}
PREVIOUS = runpy.run_path(str(UNIT.parent / "0004-core50-color-filter" / "run.py"))
rejected_rgb = PREVIOUS["rejected_rgb"]
point_report = PREVIOUS["point_report"]


def frame_index(names, prefix):
    index = {key: {} for key in CASES.values()}
    for name in names:
        match = READINESS["MEMBER"].fullmatch(name)
        if not match or match[3] != prefix:
            continue
        key = (int(match[1]), int(match[2]))
        if key not in index:
            continue
        frame = int(match[6])
        if key != (int(match[4]), int(match[5])) or frame in index[key]:
            raise ValueError(f"inconsistent or duplicate frame: {name}")
        index[key][frame] = name
    return index


def read_manifest(scratch):
    manifest = json.loads((scratch / "manifest.json").read_bytes())
    rows = manifest["cases"]
    if manifest["protocol_commit"] != PROTOCOL_COMMIT or rows.keys() != CASES.keys():
        raise ValueError("scratch manifest does not match the frozen six cases")
    for case, row in rows.items():
        if (row["session"], row["object"]) != CASES[case]:
            raise ValueError(f"{case}: wrong session or object for the opaque ID")
    for kind, (url, _) in SOURCES.items():
        if manifest["archives"][kind]["url"] != url:
            raise ValueError(f"{kind}: scratch manifest does not name the official archive")
    return manifest


def prepare(scratch):
    scratch.mkdir(parents=True, exist_ok=True)
    cache = scratch / "manifest.json"
    if cache.is_file():
        rows = read_manifest(scratch)["cases"]
        previews = {case: PRIOR["load_prepared_asset"](scratch, case, "rgb", row["rgb"])
                    for case, row in rows.items() if row["rgb"] is not None}
        return PRIOR["publish_sheet"](scratch, previews)

    manifest = {"protocol_commit": PROTOCOL_COMMIT, "archives": {}, "cases": {}}
    previews = {}
    step = "open official archives"
    try:
        with ExitStack() as stack:
            files = {kind: stack.enter_context(PRIOR["RangeArchive"](url)) for kind, (url, _) in SOURCES.items()}
            step = "read official archive directories"
            with ThreadPoolExecutor(max_workers=2) as pool:
                archives = {kind: stack.enter_context(archive)
                            for kind, archive in zip(SOURCES, pool.map(ZipFile, files.values()))}
            indexes = {}
            for kind, (url, prefix) in SOURCES.items():
                archive = archives[kind]
                indexes[kind] = frame_index(archive.namelist(), prefix)
                manifest["archives"][kind] = {"url": url, **READINESS["archive_identity"](files[kind], archive)}
            print("Read both official ZIP directories", flush=True)

            for case, key in CASES.items():
                frame = PRIOR["select_frame"](indexes["rgb"][key], indexes["depth"][key])
                row = {"session": key[0], "object": key[1], "frame_id": frame, "rgb": None, "depth": None}
                manifest["cases"][case] = row
                if frame is None:
                    continue
                for kind in SOURCES:
                    step = f"read {kind} member for panel {case}"
                    name = indexes[kind][key][frame]
                    row[kind], image = PRIOR["read_asset"](archives[kind], name, scratch / f"{case}-{kind}.png")
                    if kind == "rgb":
                        previews[case] = image
    except (BadZipFile, EOFError, HTTPException, OSError, ValueError) as error:
        checkpoint = {"step": step, "type": type(error).__name__, "message": str(error)}
        result = UNIT / "result.json"
        if not result.is_file() or json.loads(result.read_bytes()).get("status") == "pending":
            PRIOR["write_json"](result, {**manifest, "status": "pending", "error": checkpoint})
        print("PENDING " + json.dumps(checkpoint))
        return 1

    PRIOR["write_json"](cache, manifest)
    return PRIOR["publish_sheet"](scratch, previews)


def committed_probes():
    root = UNIT.parents[2]
    path = UNIT / "probes.json"
    relative = path.relative_to(root).as_posix()
    commit = subprocess.check_output(["git", "log", "-1", "--format=%H", "--", relative], cwd=root, text=True).strip()
    if not commit or commit == PROTOCOL_COMMIT:
        raise ValueError("probes.json must be committed after the frozen protocol before scoring")
    subprocess.run(["git", "merge-base", "--is-ancestor", PROTOCOL_COMMIT, commit], cwd=root, check=True)
    payload = subprocess.check_output(["git", "show", f"{commit}:{relative}"], cwd=root)
    if path.read_bytes().replace(b"\r\n", b"\n") != payload.replace(b"\r\n", b"\n"):
        raise ValueError("working probes.json differs from the committed annotations")
    return payload, commit


def load_pair(scratch, case, row):
    frame = row["frame_id"]
    if frame is None and row["rgb"] is None and row["depth"] is None:
        return None, None
    if type(frame) is not int or frame < 50:
        raise ValueError(f"{case}: invalid prepared frame ID")
    images = []
    for kind, (_, prefix) in SOURCES.items():
        expected = row[kind]
        match = READINESS["MEMBER"].fullmatch(expected["member"])
        if (not match or match[3] != prefix or int(match[6]) != frame or match[6] != expected["filename_frame_id"]
                or (int(match[1]), int(match[2])) != CASES[case]
                or (int(match[4]), int(match[5])) != CASES[case]):
            raise ValueError(f"{case}/{kind}: wrong source member for this frame")
        images.append(PRIOR["load_prepared_asset"](scratch, case, kind, expected))
    return images


def score_frame(rgb, depth, annotation):
    full = all(len(annotation[label]) == 3 for label in LABELS)
    valid_count = 0
    if rgb is not None and depth is not None and rgb.size == depth.size == (128, 128):
        rgba = depth.convert("RGBA")
        gray = np.asarray(rgba.convert("L"))
        valid = np.asarray(rgba.getchannel("A")) > 0
        valid_count = int(valid.sum())
    arms = {}
    if valid_count:
        rejected = rejected_rgb(rgb)
    for arm, percentile in ARMS.items():
        threshold = None
        mask = None
        if valid_count:
            threshold = float(np.percentile(gray[valid], percentile, method="linear"))
            mask = valid & (gray >= threshold) & ~rejected
        arms[arm] = {"percentile": percentile, "threshold": threshold, **point_report(annotation, mask, full)}
    return {
        "valid_pair": valid_count > 0, "valid_depth_pixels": valid_count,
        "fully_annotated": full, "notes": annotation.get("notes", ""), "arms": arms,
    }


def score(scratch):
    payload, commit = committed_probes()
    annotations = json.loads(payload)["probes"]
    if not isinstance(annotations, dict) or annotations.keys() != CASES.keys():
        raise ValueError("probes.json must annotate every opaque panel A-F")
    for case, points in annotations.items():
        PRIOR["validate_annotation"](case, points)

    manifest = read_manifest(scratch)
    cases = {}
    for case in sorted(CASES):
        row = manifest["cases"][case]
        rgb, depth = load_pair(scratch, case, row)
        cases[case] = {**row, **score_frame(rgb, depth, annotations[case])}

    totals = {}
    for arm in ARMS:
        frames = [row["arms"][arm] for row in cases.values()]
        totals[arm] = {
            "passing_frames": sum(row["frame_pass"] for row in frames),
            "retention": {label: {stat: sum(row["retention"][label][stat] for row in frames)
                                  for stat in ("annotated", "retained", "rejected")} for label in LABELS},
        }
    baseline, filtered = (totals[arm] for arm in ARMS)
    summary = {
        "matched_frames": sum(row["valid_pair"] for row in cases.values()),
        "fully_annotated_frames": sum(row["fully_annotated"] for row in cases.values()),
        "p70_filtered_passing_frames": filtered["passing_frames"],
        "passing_frame_gain": filtered["passing_frames"] - baseline["passing_frames"],
        "object_probes_lost": baseline["retention"]["object"]["retained"] - filtered["retention"]["object"]["retained"],
        "p70_hand_probes_retained": filtered["retention"]["hand"]["retained"],
        "p70_background_probes_retained": filtered["retention"]["background"]["retained"],
    }
    advance = (summary["matched_frames"] == 6 and summary["fully_annotated_frames"] == 6
               and summary["p70_filtered_passing_frames"] >= 5 and summary["passing_frame_gain"] >= 1
               and summary["object_probes_lost"] <= 1 and summary["p70_hand_probes_retained"] <= 3
               and summary["p70_background_probes_retained"] <= 3)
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
            "coordinates": "Zero-based (x, y), sampled as mask[y, x]",
            "matched_frames": "Matched 128x128 RGB and depth PNGs with at least one alpha-positive depth pixel",
            "arms": "Keep alpha-positive grayscale depth at or above its linear percentile, excluding either RGB rejection branch",
            "mask_sha256": "SHA-256 of row-major uint8 mask with values 0 and 1",
        },
        "cases": cases,
        "arm_totals": totals,
        "summary": summary,
        "decision": "advance" if advance else "revise",
    }
    PRIOR["write_json"](UNIT / "result.json", report)
    print("Wrote result.json")
    print(json.dumps(summary, sort_keys=True))
    print(json.dumps(totals, sort_keys=True))
    print(f"Decision: {report['decision']}")
    return 0


def self_check():
    sample = Image.new("RGB", (16, 1))
    sample.putdata([(96, 41, 21), (95, 41, 21), (100, 85, 80), (100, 84, 85),
                    (221, 236, 171), (221, 237, 171), (220, 216, 185), (225, 212, 170), (20, 210, 41),
                    (96, 40, 21), (96, 41, 20), (100, 75, 100), (75, 100, 21),
                    (221, 210, 171), (221, 230, 221), (230, 221, 221)])
    assert rejected_rgb(sample).tolist() == [[True, False, False, True, True] + [False] * 11]
    points = {"object": [[16, 16], [24, 16], [32, 16]], "hand": [[16, 32], [24, 32], [32, 32]],
              "background": [[84, 96], [92, 96], [100, 96]]}
    PRIOR["validate_annotation"]("A", points)
    rgb = Image.new("RGB", (128, 128), (55, 70, 110))
    rgb.putpixel((16, 32), (96, 41, 21))
    rgb.putpixel((24, 32), (221, 236, 171))
    depth = Image.new("RGBA", (128, 128), (10, 10, 10, 255))
    depth.paste((180, 180, 180, 255), (0, 40, 128, 65))
    depth.paste((110, 110, 110, 255), (0, 0, 128, 20))
    depth.paste((180, 180, 180, 255), (0, 65, 128, 68))
    for x, y in points["hand"]:
        depth.putpixel((x, y), (180, 180, 180, 255))
    depth.putpixel((32, 16), (255, 255, 255, 0))
    scores = score_frame(rgb, depth, points)
    old, new = (scores["arms"][arm] for arm in ARMS)
    assert (old["threshold"], new["threshold"]) == (180, 110)
    assert (old["frame_pass"], new["frame_pass"]) == (False, True)
    assert (old["retention"]["object"]["retained"], new["retention"]["object"]["retained"]) == (0, 2)
    assert not new["points"]["object"][2]["kept"]
    for arm in (old, new):
        assert [point["kept"] for point in arm["points"]["hand"]] == [False, False, True]
    short = {**points, "object": points["object"][:2], "notes": "Ambiguous object boundary"}
    assert not score_frame(rgb, depth, short)["arms"]["p70_filtered"]["frame_pass"]
    for invalid in (None, Image.new("RGBA", (128, 128)), Image.new("RGB", (1, 1))):
        assert not score_frame(rgb, invalid, points)["valid_pair"]
    linear = Image.new("RGBA", (128, 128))
    for i, gray in enumerate((0, 10, 20, 30, 40, 50)):
        linear.putpixel((i, 0), (gray, gray, gray, 1))
    arms = score_frame(rgb, linear, points)["arms"]
    assert (arms["p80_filtered"]["threshold"], arms["p70_filtered"]["threshold"]) == (40, 35)
    print("PASS strict RGB thresholds, linear paired p70/p80 masks, probe retention, and invalid pairs")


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
