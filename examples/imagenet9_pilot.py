"""Export a class-balanced set of ImageNet-9 pairs for audit.py."""

import argparse
import csv
import hashlib
import json
import tarfile
from collections import defaultdict
from io import BytesIO
from pathlib import Path, PurePosixPath

import torch
from PIL import Image
from torchvision.models import ResNet50_Weights, resnet50


CONDITIONS = ("mixed_same", "mixed_rand")
SAMPLE_SEED = 42
PER_CLASS = 10
CHECKPOINT_SHA256 = "0676ba61b6795bbe1773cffd859882e5e297624d384b6993f7c9e683e722fb8a"


def select_pairs(archive):
    variants = {condition: {} for condition in CONDITIONS}
    for member in archive.getmembers():
        parts = PurePosixPath(member.name).parts
        if len(parts) != 5 or not member.isfile():
            continue
        root, condition, split, category, filename = parts
        if root != "bg_challenge" or condition not in variants or split != "val":
            continue
        foreground, separator, _ = filename.partition("_bg_")
        if not foreground.startswith("fg_") or not separator:
            continue
        key = (int(category.split("_", 1)[0]), foreground)
        if key in variants[condition]:
            raise ValueError(f"Duplicate foreground {key} in {condition}")
        variants[condition][key] = member

    groups = defaultdict(list)
    for key in variants["mixed_same"].keys() & variants["mixed_rand"].keys():
        groups[key[0]].append(key)
    if set(groups) != set(range(9)) or any(len(keys) < PER_CLASS for keys in groups.values()):
        raise ValueError("The archive needs at least ten matched pairs in each of the nine validation classes.")

    chosen = []
    for category, keys in sorted(groups.items()):
        ranked = sorted(keys, key=lambda key: hashlib.sha256(f"{SAMPLE_SEED}:{category}:{key[1]}".encode()).digest())
        chosen.extend(ranked[:PER_CLASS])
    return chosen, variants


def predict_pairs(archive, chosen, variants, model, transform):
    # Archive order avoids repeated backwards seeks through the gzip stream.
    jobs = [(variants[condition][key], key, condition) for key in chosen for condition in CONDITIONS]
    jobs.sort(key=lambda job: job[0].offset_data)
    predictions = defaultdict(dict)
    with torch.inference_mode():
        for start in range(0, len(jobs), 16):
            batch = jobs[start:start + 16]
            images = []
            for member, _, _ in batch:
                with archive.extractfile(member) as image_file, Image.open(BytesIO(image_file.read())) as image:
                    images.append(transform(image.convert("RGB")))
            indices = model(torch.stack(images)).argmax(dim=1).tolist()
            for (_, key, condition), index in zip(batch, indices):
                predictions[key][condition] = index
    return predictions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, help="directory with the archive, mappings and checkpoint listed in docs/BENCHMARK.md")
    parser.add_argument("--output", type=Path, required=True, help="path for paired predictions CSV")
    args = parser.parse_args()
    torch.set_num_threads(4)
    checkpoint = args.inputs / "resnet50-0676ba61.pth"
    with checkpoint.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != CHECKPOINT_SHA256:
            parser.error("Checkpoint hash does not match torchvision ResNet-50 IMAGENET1K_V1.")
    model = resnet50().eval()
    load_options = {"weights_only": True, "map_location": "cpu"}
    model.load_state_dict(torch.load(checkpoint, **load_options))
    transform = ResNet50_Weights.IMAGENET1K_V1.transforms()
    mapping = json.loads((args.inputs / "in_to_in9.json").read_text(encoding="utf-8"))
    classes = (args.inputs / "in9_classes.txt").read_text(encoding="utf-8").splitlines()
    class_names = {index: line.split()[0].lower() for index, line in enumerate(classes) if line.strip()}
    with tarfile.open(args.inputs / "backgrounds_challenge_data.tar.gz", "r:gz") as archive:
        chosen, variants = select_pairs(archive)
        predictions = predict_pairs(archive, chosen, variants, model, transform)

    with args.output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("case_id", "expected", "original_prediction", "swapped_prediction"))
        for key in chosen:
            category, foreground = key
            predicted = [class_names.get(mapping[str(predictions[key][side])], "outside-in9") for side in CONDITIONS]
            writer.writerow((f"{category:02}-{foreground}", class_names[category], *predicted))
    print(f"Wrote {len(chosen)} paired predictions to {args.output}")


if __name__ == "__main__":
    main()
