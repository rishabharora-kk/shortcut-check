# ImageNet-9 audit pilot

On 6 December 2026, Shortcut Check evaluated TorchVision ResNet-50
IMAGENET1K_V1 on 90 foreground-matched pairs from Madry Lab's ImageNet-9
Backgrounds Challenge. Both conditions are composites made with photographic
foregrounds. `original_prediction` uses the same-class replacement condition
and `swapped_prediction` uses the random replacement condition. A random
replacement can be from the same class. [Benchmark and method](https://github.com/MadryLab/backgrounds_challenge) · [Model and preprocessing](https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.resnet50.html)

| Measure | Result |
| --- | ---: |
| Same-class replacement accuracy | 82/90 (91.1%) |
| Random replacement accuracy | 69/90 (76.7%) |
| Prediction flips | 16/90 (17.8%) |
| Correct to wrong | 14/90 (15.6%) |
| At least one wrong prediction | 22/90 (24.4%) |

This is a single-checkpoint, class-balanced pilot of the audit on third-party
data. The published full benchmark uses a different scope. The pilot does not
measure how well a mitigation transfers to a natural capture session.

## Reproduce

The checked-in [90 paired predictions](../data/imagenet9-pilot.csv) can be
audited with Python alone. The example release gate exits with `1` because
the flip rate exceeds 0.10 and swapped accuracy is below 0.85.

```sh
python audit.py data/imagenet9-pilot.csv --max-flip-rate 0.10 --min-swapped-accuracy 0.85
```

To regenerate predictions, keep the inputs below in one local directory and
use Python 3.11, Pillow 12.2.0, PyTorch 2.14.0 and TorchVision 0.29.0.
Use the CPU wheels for the optional PyTorch dependencies. The demo and the
audit CLI do not require them.

| Input | Source and identity |
| --- | --- |
| `backgrounds_challenge_data.tar.gz` | [Madry Lab data release](https://github.com/MadryLab/backgrounds_challenge/releases/tag/data). SHA-256 `2d66f571b0492986b347e37d2ee498ed34b58012af425d772dacda4422896fe7`. |
| `in_to_in9.json` and `in9_classes.txt` | [Madry Lab source pinned to 46d224b](https://github.com/MadryLab/backgrounds_challenge/tree/46d224bb02a296681eddbae44a49da9abb5ba038). |
| `resnet50-0676ba61.pth` | [Official TorchVision checkpoint](https://download.pytorch.org/models/resnet50-0676ba61.pth). SHA-256 `0676ba61b6795bbe1773cffd859882e5e297624d384b6993f7c9e683e722fb8a`. |

```sh
python examples/imagenet9_pilot.py /path/to/inputs --output pilot.csv
python audit.py pilot.csv
```

The exporter matches both validation variants by the filename's foreground ID
within each class. It chooses ten unique IDs per class by a deterministic hash
ranking with seed 42, runs standard TorchVision preprocessing, and maps ImageNet
top-1 predictions through the authors' class map. The CSV includes every pair,
including those wrong on both conditions. Its SHA-256 is
`59290316ec8a45723b19d7c31f4fc6a74f69f36cf853e2b9d2a9d3ac9775aacc`.
A second inference run regenerated the exact CSV bytes.

[Paper scope and next evidence gate](PAPER.md)
