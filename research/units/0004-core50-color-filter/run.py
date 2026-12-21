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
PROTOCOL_COMMIT = "0baf6882a31bac1298e17c25e9f76511aa08fa08"
COMMAND = "python research/units/0004-core50-color-filter/run.py"
PRIOR = runpy.run_path(str(UNIT.parent / "0003-core50-object-probes" / "run.py"))
READINESS = PRIOR["READINESS"]
SOURCES = READINESS["ARCHIVES"]
CASES = dict(zip("DAFBEC", ((session, obj) for session in (2, 4, 8) for obj in (22, 42))))
LABELS = PRIOR["LABELS"]
ARMS = ("baseline", "filtered")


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


def rejected_rgb(image):
    rgb = np.asarray(image.convert("RGB"), dtype=np.int16)
    red, green, blue = np.moveaxis(rgb, -1, 0)
    difference = np.abs(red - green)
    first = ((red > 95) & (green > 40) & (blue > 20) & (np.ptp(rgb, axis=-1) > 15)
             & (difference > 15) & (red > green) & (red > blue))
    second = ((red > 220) & (green > 210) & (blue > 170) & (difference <= 15)
              & (red > blue) & (green > blue))
    return first | second


def point_report(annotation, mask, full):
    decisions = {
        label: [{"x": x, "y": y, "kept": bool(mask[y, x]) if mask is not None else None}
                for x, y in annotation[label]]
        for label in LABELS
    }
    retention = {label: {
        "annotated": len(points),
        "retained": sum(point["kept"] is True for point in points),
        "rejected": sum(point["kept"] is False for point in points),
    } for label, points in decisions.items()}
    frame_pass = (mask is not None and full and retention["object"]["retained"] >= 2
                  and retention["hand"]["rejected"] >= 2 and retention["background"]["rejected"] >= 2)
    return {
        "frame_pass": frame_pass,
        "mask_sha256": sha256(mask.astype(np.uint8).tobytes()).hexdigest() if mask is not None else None,
        "points": decisions,
        "retention": retention,
    }


def score_frame(rgb, depth, annotation):
    stats, baseline = READINESS["evaluate_mask"](depth) if depth is not None and rgb is not None else (None, None)
    valid = stats is not None and stats["valid_pixels"] > 0
    full = all(len(annotation[label]) == 3 for label in LABELS)
    baseline = baseline if valid else None
    filtered = baseline & ~rejected_rgb(rgb) if valid else None
    return {
        "valid_pair": valid,
        "fully_annotated": full,
        "threshold": stats["threshold"] if stats else None,
        "valid_depth_pixels": stats["valid_pixels"] if stats else None,
        "notes": annotation.get("notes", ""),
        "arms": {"baseline": point_report(annotation, baseline, full),
                 "filtered": point_report(annotation, filtered, full)},
    }


def score(scratch):
    payload, commit = committed_probes()
    annotations = json.loads(payload)["probes"]
    if not isinstance(annotations, dict) or annotations.keys() != CASES.keys():
        raise ValueError("probes.json must annotate every opaque panel A–F")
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
        "filtered_passing_frames": filtered["passing_frames"],
        "passing_frame_gain": filtered["passing_frames"] - baseline["passing_frames"],
        "object_probes_lost": baseline["retention"]["object"]["retained"] - filtered["retention"]["object"]["retained"],
    }
    advance = (summary["matched_frames"] == 6 and summary["fully_annotated_frames"] == 6
               and summary["filtered_passing_frames"] >= 5 and summary["passing_frame_gain"] >= 1
               and summary["object_probes_lost"] <= 1)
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
            "baseline": "Keep alpha-positive grayscale depth pixels at or above their linear 80th percentile",
            "filtered": "Subtract either fixed raw RGB rejection branch in method.md from the baseline",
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
    sample = Image.new("RGB", (9, 1))
    sample.putdata([(96, 41, 21), (95, 41, 21), (100, 85, 80), (100, 84, 85),
                    (221, 236, 171), (221, 237, 171), (220, 216, 185), (225, 212, 170), (20, 210, 41)])
    assert rejected_rgb(sample).tolist() == [[True, False, False, True, True, False, False, False, False]]
    points = {"object": [[16, 16], [24, 16], [32, 16]], "hand": [[16, 32], [24, 32], [32, 32]],
              "background": [[84, 96], [92, 96], [100, 96]]}
    PRIOR["validate_annotation"]("A", points)
    rgb = Image.new("RGB", (128, 128), (55, 70, 110))
    rgb.putpixel((16, 32), (96, 41, 21))
    rgb.putpixel((24, 32), (221, 236, 171))
    depth = Image.new("RGBA", (128, 128), (10, 10, 10, 255))
    depth.paste((180, 180, 180, 255), (0, 0, 80, 64))
    scores = score_frame(rgb, depth, points)
    assert scores["threshold"] == 180 and not scores["arms"]["baseline"]["frame_pass"]
    assert scores["arms"]["filtered"]["frame_pass"]
    assert scores["arms"]["filtered"]["retention"]["object"]["retained"] == 3
    short = {**points, "object": points["object"][:2], "notes": "Ambiguous object boundary"}
    assert not score_frame(rgb, depth, short)["arms"]["filtered"]["frame_pass"]
    assert not score_frame(rgb, Image.new("RGBA", (128, 128)), points)["valid_pair"]
    assert not score_frame(rgb, None, points)["arms"]["filtered"]["frame_pass"]
    print("PASS strict RGB thresholds, signed arithmetic, paired scoring, and invalid-pair rules")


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
