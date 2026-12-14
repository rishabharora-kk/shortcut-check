"""Check CORe50 RGB/depth archive and mask feasibility on six frozen cases."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

import aiohttp
import fsspec
import numpy as np
from PIL import Image


PROTOCOL_COMMIT = "865d1f568087df10a0190e56a2168598015a1bc5"
OFFICIAL_PAGE = "https://vlomonaco.github.io/core50/#download"
SOURCE = "http://bias.csr.unibo.it/maltoni/download/core50/"
ARCHIVES = {
    "rgb": (SOURCE + "core50_128x128.zip", "C"),
    "depth": (SOURCE + "core50_128x128_depth.zip", "D"),
}
RESULT = Path(__file__).with_name("result.json")
COMMAND = "python research/units/0002-core50-readiness/run.py"
SESSIONS = (3, 7, 10)
OBJECTS = {21: "can", 41: "cup"}
DIMENSIONS = (128, 128)
BLOCK_SIZE = 1_048_576
MEMBER = re.compile(r"(?:.*/)?s(\d+)/o(\d+)/([CD])_(\d+)_(\d+)_(\d+)\.png")


def frame_index(names, prefix):
    index = {(session, obj): {} for session in SESSIONS for obj in OBJECTS}
    for name in names:
        match = MEMBER.fullmatch(name)
        if not match or match[3] != prefix:
            continue
        key = (int(match[1]), int(match[2]))
        if key not in index:
            continue
        if key != (int(match[4]), int(match[5])):
            raise ValueError(f"archive path and filename disagree for {name}")
        frame = int(match[6])
        if frame in index[key]:
            raise ValueError(f"duplicate {prefix} frame ID {frame} for {key}")
        index[key][frame] = name
    return index


def matched_frame(rgb, depth):
    return min(rgb.keys() & depth.keys(), default=None)


def archive_identity(file, archive):
    identity = sha256()
    entries = archive.infolist()
    for entry in entries:
        fields = (entry.filename, entry.CRC, entry.compress_size, entry.file_size, entry.header_offset)
        identity.update((json.dumps(fields, separators=(",", ":")) + "\n").encode("utf-8"))
    return {
        "length_bytes": file.size,
        "zip_entries": len(entries),
        "zip_index_sha256": identity.hexdigest(),
    }


def read_member(archive, filename):
    entry = archive.getinfo(filename)
    if not 0 < entry.file_size <= BLOCK_SIZE:
        raise ValueError(f"unexpected size for a 128x128 PNG: {filename} ({entry.file_size} bytes)")
    payload = archive.read(entry)
    with Image.open(BytesIO(payload), formats=["PNG"]) as image:
        dimensions = image.size
        mode = image.mode
        if dimensions == DIMENSIONS:
            image.load()
            decoded = image.copy()
        else:
            decoded = None
    return {
        "member": filename,
        "filename_frame_id": MEMBER.fullmatch(filename)[6],
        "bytes": len(payload),
        "sha256": sha256(payload).hexdigest(),
        "width": dimensions[0],
        "height": dimensions[1],
        "mode": mode,
    }, decoded


def evaluate_mask(image):
    rgba = image.convert("RGBA")
    gray = np.asarray(rgba.convert("L"))
    valid = np.asarray(rgba.getchannel("A")) > 0
    valid_count = int(valid.sum())
    threshold = float(np.percentile(gray[valid], 80, method="linear")) if valid_count else None
    mask = valid & (gray >= threshold) if threshold is not None else valid
    count = int(mask.sum())
    area = count / (DIMENSIONS[0] * DIMENSIONS[1])
    touches_center = bool(mask[48:80, 48:80].any())
    return {
        "valid_pixels": valid_count,
        "threshold": threshold,
        "mask_pixels": count,
        "area_fraction": area,
        "center_intersection": touches_center,
        "usable": 0.05 <= area <= 0.80 and touches_center,
        "mask_sha256": sha256(mask.astype(np.uint8).tobytes()).hexdigest(),
    }, mask


def summarize(pairs):
    matched = [pair for pair in pairs if pair["frame_id"] is not None]
    return {
        "matched_rgb_depth_pairs": len(matched),
        "represented_sessions": len({pair["session"] for pair in matched}),
        "dimension_mismatches": sum(not pair["dimensions_match"] for pair in matched),
        "usable_foreground_masks": sum(bool(pair["mask"] and pair["mask"]["usable"]) for pair in matched),
    }


def run(contact_sheet=None):
    report = {
        "schema_version": 1,
        "protocol_commit": PROTOCOL_COMMIT,
        "official_download_page": OFFICIAL_PAGE,
        "commands": {
            "install": 'python -m pip install -r requirements.txt "fsspec[http]==2026.7.0" "aiohttp==3.14.3"',
            "self_check": COMMAND + " --self-check",
            "measure": COMMAND,
            "replay": COMMAND + " --check",
            "contact_sheet": COMMAND + " --check --contact-sheet <scratch.png>",
        },
        "conventions": {
            "access": "HTTP range reads with 1048576-byte readahead, without extracting members to disk",
            "zip_index_sha256": "SHA256 of one compact JSON line per ZIP entry, in archive order: filename, CRC32, compressed size, uncompressed size, header offset",
            "selection": "Numerically lowest intersecting filename frame ID for each frozen session and object",
            "depth": "Grayscale intensity, valid when alpha > 0; larger intensities are nearer",
            "mask": "Valid grayscale pixels at or above the NumPy linear 80th percentile",
            "mask_sha256": "SHA256 of row-major uint8 mask with values 0 and 1",
            "pass": "Area fraction of the full 128x128 frame in [0.05, 0.80] and any mask pixel in [48:80,48:80]",
        },
        "archives": {kind: {"url": url} for kind, (url, _) in ARCHIVES.items()},
        "pairs": [],
    }
    sheet = Image.new("RGB", (256, 128 * len(SESSIONS) * len(OBJECTS))) if contact_sheet else None
    step = "open official archives"
    try:
        with ExitStack() as stack:
            archives = {}
            indexes = {}
            for kind, (url, prefix) in ARCHIVES.items():
                step = f"access {kind} archive"
                file = stack.enter_context(fsspec.open(
                    url, "rb", block_size=BLOCK_SIZE, cache_type="readahead",
                    client_kwargs={"trust_env": True, "timeout": aiohttp.ClientTimeout(total=75)},
                ))
                report["archives"][kind]["length_bytes"] = file.size
                archive = stack.enter_context(ZipFile(file))
                report["archives"][kind].update(archive_identity(file, archive))
                archives[kind] = archive
                indexes[kind] = frame_index(archive.namelist(), prefix)

            for session in SESSIONS:
                for obj, label in OBJECTS.items():
                    key = (session, obj)
                    row = {"key": f"s{session}/o{obj}", "session": session, "object": obj, "label": label}
                    rgb, depth = indexes["rgb"][key], indexes["depth"][key]
                    frame = matched_frame(rgb, depth)
                    row["frame_id"] = frame
                    if frame is None:
                        row.update(rgb=None, depth=None, dimensions_match=None, mask=None)
                    else:
                        step = f"read RGB member for {row['key']}"
                        row["rgb"], rgb_image = read_member(archives["rgb"], rgb[frame])
                        step = f"read depth member for {row['key']}"
                        row["depth"], depth_image = read_member(archives["depth"], depth[frame])
                        row["dimensions_match"] = rgb_image is not None and depth_image is not None
                        row["mask"] = None
                        if row["dimensions_match"]:
                            row["mask"], mask = evaluate_mask(depth_image)
                            if sheet is not None:
                                top = 128 * len(report["pairs"])
                                sheet.paste(rgb_image, (0, top))
                                sheet.paste(Image.fromarray(mask), (128, top))
                    report["pairs"].append(row)
    except (aiohttp.ClientError, BadZipFile, EOFError, OSError, ValueError) as error:
        report["status"] = "blocked"
        report["error"] = {"step": step, "type": type(error).__name__, "message": str(error)}
        report["summary"] = dict.fromkeys(summarize([]))
    else:
        report["status"] = "measured"
        report["summary"] = summarize(report["pairs"])
        if sheet is not None:
            sheet.save(contact_sheet, format="PNG")
    return report


def self_check():
    rgb = frame_index(["rgb/s3/o21/C_03_21_10.png", "rgb/s3/o21/C_03_21_9.png"], "C")
    depth = frame_index(["depth/s3/o21/D_03_21_10.png", "depth/s3/o21/D_03_21_09.png"], "D")
    assert matched_frame(rgb[(3, 21)], depth[(3, 21)]) == 9

    rgba = np.full((128, 128, 4), 10, dtype=np.uint8)
    rgba[32:96, 32:96, :3] = 180
    rgba[0, 0] = (255, 255, 255, 0)
    mask, _ = evaluate_mask(Image.fromarray(rgba))
    assert mask["valid_pixels"] == 16_383 and mask["threshold"] == 180
    assert mask["mask_pixels"] == 4_096 and mask["area_fraction"] == 0.25
    assert mask["center_intersection"] and mask["usable"]

    rgba[:, :, 3] = 0
    invalid, _ = evaluate_mask(Image.fromarray(rgba))
    assert invalid["threshold"] is None and not invalid["usable"]
    print("PASS numeric shared-frame selection, pixel validity, and mask rules")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--self-check", action="store_true", help="check frame selection and mask rules offline")
    mode.add_argument("--check", action="store_true", help="compare a fresh live run with result.json")
    parser.add_argument("--contact-sheet", type=Path, help="save RGB / mask pairs to a scratch PNG")
    args = parser.parse_args()
    if args.self_check:
        self_check()
        return 0

    report = run(args.contact_sheet)
    if args.check:
        if not RESULT.is_file() or json.loads(RESULT.read_text(encoding="utf-8")) != report:
            print("FAIL result.json differs from a fresh CORe50 run")
            if report["status"] == "blocked":
                print(json.dumps(report["error"]))
            return 1
        print("Verified result.json against a fresh CORe50 run")
    elif report["status"] == "blocked" and RESULT.is_file():
        print("Kept existing result.json")
    else:
        RESULT.write_bytes((json.dumps(report, indent=2, allow_nan=False) + "\n").encode("utf-8"))
        print("Wrote result.json")
    if report["status"] == "blocked":
        print("BLOCKED " + json.dumps(report["error"]))
        return 1
    print(json.dumps(report["summary"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
