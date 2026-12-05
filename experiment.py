"""Render and score an original synthetic background-shortcut experiment.

Both arms fit ridge classifiers on the same object identities and feature
vector: border color, top-to-body width, and width-to-height ratio. The two
shape cues are scaled down relative to the conspicuous color cue. Each model
sees one image per training identity. Only the assignment of the background
palette changes between arms. Confidence is a sigmoid of the absolute margin.
"""

import argparse
import base64
from dataclasses import dataclass
from io import BytesIO
import json
import math
from pathlib import Path
from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from audit import score_pairs


SIDE = 144
SPRITE_SIZE = (160, 216)
DEFAULT_SEED = 42
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "data" / "experiment.json"
LABELS = ("bottle", "can")
PALETTES = {
    "blue": ((105, 160, 190), (86, 142, 174)),
    "sand": ((215, 166, 119), (198, 145, 97)),
}
MATCHED = {"bottle": "blue", "can": "sand"}
OTHER = {"blue": "sand", "sand": "blue"}
Y, X = np.mgrid[:SIDE, :SIDE] / (SIDE - 1)


@dataclass(frozen=True)
class Identity:
    id: str
    label: str
    correlated: str
    balanced: str


def identities(offset, per_label, exceptions, rng):
    """Preassign disjoint physical-object IDs and palette choices before rendering."""
    rows = []
    for label in LABELS:
        matched = MATCHED[label]
        correlated = [matched] * (per_label - exceptions) + [OTHER[matched]] * exceptions
        balanced = ["blue", "sand"] * (per_label // 2)
        rng.shuffle(correlated)
        rng.shuffle(balanced)
        rows.extend(zip([label] * per_label, correlated, balanced))
    rng.shuffle(rows)
    return [Identity(f"object-{offset + index:03}", *row) for index, row in enumerate(rows, 1)]


def colored_body(mask, base):
    """Light a curved body with a softbox highlight and shaded edges."""
    x = np.arange(SPRITE_SIZE[0])
    y = np.arange(SPRITE_SIZE[1])[:, None]
    light = 35 * np.exp(-((x - 51) / 27) ** 2) - 36 * ((x - 83) / 70) ** 2
    light = light + 8 * np.exp(-((y - 51) / 67) ** 2)
    rgb = np.uint8(np.clip(np.array(base) + light[:, :, None], 0, 255))
    body = Image.new("RGBA", SPRITE_SIZE)
    body.paste(Image.fromarray(rgb), mask=mask)
    return body


def foreground(label, rng):
    ink = (24, 28, 32)
    metal = (164, 179, 184)
    color = rng.choice([(110, 48, 62), (44, 94, 73), (46, 79, 110), (124, 74, 43)])
    print_color = rng.choice([(234, 214, 163), (224, 222, 203), (211, 230, 211)])
    mask = Image.new("L", SPRITE_SIZE)
    shape = ImageDraw.Draw(mask)
    span = rng.randint(-6, 6)
    if label == "bottle":
        neck = rng.randint(15, 22)
        shoulder = rng.randint(70, 82)
        left, right = 39 - span, 121 + span
        outline = [
            (80 - neck, 35), (80 + neck, 35), (80 + neck, 51),
            (right - 8, shoulder - 9), (right, shoulder + 5), (right, 193),
            (right - 4, 204), (right - 14, 209), (left + 14, 209),
            (left + 4, 204), (left, 193), (left, shoulder + 5),
            (left + 8, shoulder - 9), (80 - neck, 51),
        ]
        shape.polygon(outline, fill=255)
        body = colored_body(mask, color)
        draw = ImageDraw.Draw(body)
        draw.line(outline + [outline[0]], fill=ink, width=5, joint="curve")
        draw.rounded_rectangle((76 - neck, 10, 84 + neck, 44), radius=7, fill=ink)
        draw.rounded_rectangle((80 - neck, 14, 80 + neck, 38), radius=4, fill=(63, 69, 70))
        for x in range(84 - neck, 79 + neck, 6):
            draw.line((x, 20, x, 34), fill=(94, 99, 98), width=2)
        draw.line((left + 8, shoulder + 12, left + 8, 186), fill=print_color, width=3)
        draw.rounded_rectangle((left + 15, 105, right - 15, 167), 5, fill=print_color)
        draw.ellipse((66, 115, 92, 141), fill=color)
        draw.arc((70, 119, 89, 138), 190, 465, fill=print_color, width=3)
        draw.line((left + 21, 151, right - 22, 151), fill=color, width=3)
        draw.line((left + 25, 158, right - 26, 158), fill=color, width=2)
    else:
        left, right = 29 - span, 131 + span
        top = rng.randint(24, 34)
        shape.rounded_rectangle((left, top, right, 210), radius=16, fill=255)
        body = colored_body(mask, color)
        draw = ImageDraw.Draw(body)
        draw.rounded_rectangle((left, top, right, 210), radius=16, outline=ink, width=5)
        draw.ellipse((left + 4, top + 2, right - 4, top + 29), fill=metal, outline=ink, width=3)
        draw.ellipse((left + 13, top + 7, right - 13, top + 23), outline=(97, 112, 116), width=2)
        draw.ellipse((71, top + 10, 91, top + 20), outline=ink, width=3)
        draw.arc((left + 4, 184, right - 4, 208), 0, 180, fill=metal, width=6)
        draw.line((left + 9, 64, left + 9, 182), fill=print_color, width=3)
        draw.rounded_rectangle((left + 17, 104, right - 16, 149), 4, fill=print_color)
        draw.ellipse((67, 112, 94, 139), outline=color, width=4)
        draw.line((74, 132, 90, 117), fill=color, width=3)
        draw.line((left + 24, 157, right - 24, 157), fill=print_color, width=3)
        draw.line((left + 31, 165, right - 31, 165), fill=print_color, width=2)

    body = body.rotate(rng.uniform(-10, 10), resample=Image.Resampling.BICUBIC, expand=True)
    scale = rng.uniform(0.44, 0.51)
    body = body.resize(tuple(round(n * scale) for n in body.size), Image.Resampling.LANCZOS)
    # Opaque support prevents the background from recoloring an antialiased edge.
    support = body.getchannel("A").point(lambda alpha: 255 if alpha >= 128 else 0)
    snug = support.getbbox()
    body = body.crop(snug)
    support = support.crop(snug)
    center, floor = SIDE // 2 + rng.randint(-9, 9), rng.randint(113, 122)
    origin = (center - body.width // 2, floor - body.height)
    return body.convert("RGB"), support, origin, (center, floor)


def background(palette, lighting, contact):
    wall, table = PALETTES[palette]
    horizon, spotlight, grain_phase = lighting
    center, floor = contact
    luminance = 30 * np.exp(-((X - spotlight) ** 2 + (Y - 0.27) ** 2) / 0.27)
    luminance -= 13 * ((X - 0.5) ** 2 + (Y - 0.5) ** 2)
    luminance += 1.5 * np.sin(35 * X + 17 * Y + grain_phase)
    luminance += 1.1 * np.sin(81 * X - 28 * Y - grain_phase)
    seam = np.clip((Y - horizon) * SIDE + 0.5, 0, 1)
    colors = np.array(wall) + seam[:, :, None] * (np.array(table) - wall)
    shadow = Image.new("L", (SIDE, SIDE))
    draw = ImageDraw.Draw(shadow)
    draw.ellipse((center - 29, floor - 5, center + 36, floor + 9), fill=115)
    draw.ellipse((center - 16, floor - 3, center + 18, floor + 4), fill=158)
    luminance -= np.asarray(shadow.filter(ImageFilter.GaussianBlur(5))) / 7
    return Image.fromarray(np.uint8(np.clip(colors + luminance[:, :, None], 0, 255)))


def render_pair(identity, original, swapped, shape_rng, scene_rng):
    body, mask, origin, contact = foreground(identity.label, shape_rng)
    lighting = (
        scene_rng.uniform(0.69, 0.74),
        scene_rng.uniform(0.18, 0.64),
        scene_rng.uniform(0, math.tau),
    )
    images = [background(palette, lighting, contact) for palette in (original, swapped)]
    for image in images:
        image.paste(body, origin, mask)
    return images, mask, origin


def features(image):
    rgb = np.asarray(image, dtype=float)
    tint = (rgb[:20, :, 2] - rgb[:20, :, 0]).mean() / 128
    dark = rgb.mean(axis=2) < 65
    ys, xs = np.where(dark)
    top, bottom = ys.min(), ys.max()
    width = xs.max() - xs.min() + 1
    shoulders = []
    for fraction in (0.12, 0.17, 0.23):
        columns = np.flatnonzero(dark[round(top + fraction * (bottom - top))])
        shoulders.append(columns.max() - columns.min() + 1)
    return [1.0, tint, 0.4 * np.mean(shoulders) / width, 0.4 * width / (bottom - top + 1)]


def fit(rows, labels):
    matrix = np.array(rows)
    targets = np.array([1 if label == "bottle" else -1 for label in labels])
    penalty = np.diag([0, 0.6, 0.6, 0.6])
    return np.linalg.solve(matrix.T @ matrix + penalty, matrix.T @ targets)


def predict(weights, image):
    margin = float(weights @ features(image))
    return {
        "label": "bottle" if margin >= 0 else "can",
        "confidence": round(1 / (1 + math.exp(-4 * abs(margin))), 6),
    }


def encode_image(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def verify_foreground(images, mask, origin):
    x, y = origin
    box = (x, y, x + mask.width, y + mask.height)
    # Check equality on the complete rendered canvas, including outside the sprite.
    footprint = Image.new("L", (SIDE, SIDE))
    footprint.paste(mask, box)
    equal = np.all(np.asarray(images[0]) == np.asarray(images[1]), axis=2)
    assert np.array_equal(equal, np.asarray(footprint) > 0), "only background pixels may change"


def run(seed):
    stream = Random(seed)
    train_split, train_shapes, train_scenes, test_split, test_shapes, test_scenes = [
        Random(stream.getrandbits(64)) for _ in range(6)
    ]
    train = identities(0, 96, 6, train_split)
    test = identities(len(train), 18, 2, test_split)
    train_ids, test_ids = ({item.id for item in partition} for partition in (train, test))
    assert len(train_ids) == len(train) and len(test_ids) == len(test) and train_ids.isdisjoint(test_ids)

    rows = {"baseline": [], "balanced": []}
    for item in train:
        images, _, _ = render_pair(item, item.correlated, item.balanced, train_shapes, train_scenes)
        for name, image in zip(rows, images):
            rows[name].append(features(image))
    labels = [item.label for item in train]
    weights = {name: fit(training_rows, labels) for name, training_rows in rows.items()}

    pairs = []
    for item in test:
        palettes = (item.correlated, OTHER[item.correlated])
        images, mask, origin = render_pair(item, *palettes, test_shapes, test_scenes)
        verify_foreground(images, mask, origin)
        pair = {"id": item.id, "label": item.label}
        for key, palette, image in zip(("original", "swapped"), palettes, images):
            pair[key] = {"background": palette, "image": encode_image(image)}
        pair["predictions"] = {
            name: {"original": predict(model, images[0]), "swapped": predict(model, images[1])}
            for name, model in weights.items()
        }
        pairs.append(pair)

    models = {}
    for name in weights:
        predictions = [
            (
                pair["label"],
                pair["predictions"][name]["original"]["label"],
                pair["predictions"][name]["swapped"]["label"],
            )
            for pair in pairs
        ]
        models[name] = score_pairs(predictions)
        original = sum(expected == before for expected, before, _ in predictions)
        swapped = sum(expected == after for expected, _, after in predictions)
        flips = sum(before != after for _, before, after in predictions)
        assert models[name] == {
            "original_accuracy": original / len(test),
            "swapped_accuracy": swapped / len(test),
            "flip_rate": flips / len(test),
        }

    if seed == DEFAULT_SEED:
        baseline, balanced = models["baseline"], models["balanced"]
        assert len(pairs) >= 32
        assert baseline["original_accuracy"] >= 0.8
        assert baseline["flip_rate"] >= 0.5
        assert balanced["swapped_accuracy"] >= 0.8
        assert baseline["flip_rate"] - balanced["flip_rate"] >= 0.2
        assert baseline["original_accuracy"] - balanced["original_accuracy"] <= 0.1

    return {
        "schema_version": 1,
        "seed": seed,
        "size": {"train": len(train), "test_pairs": len(pairs)},
        "models": models,
        "pairs": pairs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true", help="verify the existing JSON against a fresh run")
    args = parser.parse_args()
    result = run(args.seed)
    payload = (json.dumps(result, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if args.check:
        if not args.output.is_file() or args.output.read_bytes() != payload:
            parser.exit(1, f"Experiment JSON differs from the regenerated result: {args.output}\n")
        print(f"Verified {args.output} ({len(payload):,} bytes)")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(payload)
        print(f"Wrote {args.output} ({len(payload):,} bytes)")
    print(
        f"Seed {result['seed']} | {result['size']['train']} training images per model"
        f" | {result['size']['test_pairs']} held-out pairs"
    )
    for name, scores in result["models"].items():
        print(
            f"{name}: original {scores['original_accuracy']:.1%},"
            f" swapped {scores['swapped_accuracy']:.1%}, flips {scores['flip_rate']:.1%}"
        )


if __name__ == "__main__":
    main()
