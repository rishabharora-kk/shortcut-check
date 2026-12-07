# Shortcut Check

Change the background. Keep the object fixed. Measure whether the model changes
its answer. Shortcut Check shows a learned background shortcut, tests a simple
training change, and lets you apply the same regression check to your own
prediction pairs.

## Try it

Open the [public demo](https://rishabharora-kk.github.io/shortcut-check/).

From the repository root, start a local server with Python 3.11 or newer.
The browser reads the committed experiment results and requires no model setup.

```sh
python -m http.server 8000 --bind 127.0.0.1
```

Open [the local demo](http://127.0.0.1:8000). Switch between the shortcut
baseline and the balanced model on the same case. The issues CSV exports every
case for the selected model where either prediction is wrong or the class flips.

## Measured result

Each model trained on 192 generated images. Both evaluated the same 36 held-out
foregrounds, each rendered once in blue and once in sand. Seed 42 produced:

| Model | Original accuracy | Swapped accuracy | Prediction flips |
| --- | ---: | ---: | ---: |
| Shortcut baseline | 32/36 (88.9%) | 4/36 (11.1%) | 36/36 (100%) |
| Balanced model | 36/36 (100%) | 36/36 (100%) | 0/36 (0%) |

Both arms use ridge classifiers with the same foregrounds, training size,
features, and penalty. Features come from rendered pixels. Border color is the
deliberately prominent shortcut and approximate silhouette dimensions are the
shape cues. The baseline sees the dominant color for 90 of 96 training images
in each class. The balanced model sees 48 of 96 on each background in each class.
The displayed score maps the classifier margin onto a 0–1 scale. It is uncalibrated.

These results cover two controlled synthetic backgrounds. A separate 90-pair
pilot applied the same audit to ResNet-50 on photographic ImageNet-9 composites.
[External benchmark and predictions](docs/BENCHMARK.md)

## Audit your own predictions

Create held-out image pairs whose task label stays the same. Run your classifier
on both images and put the labels in a CSV. Keep both successes and failures in
the audit input so the reported rates use the full test set.

```csv
case_id,expected,original_prediction,swapped_prediction
part-001,bottle,bottle,can
part-002,can,can,can
```

```sh
python audit.py pairs.csv --max-flip-rate 0.10 --min-swapped-accuracy 0.90
```

The command prints JSON with both accuracies, the overall flip rate, the count
of correct-to-wrong changes, and failed case IDs. It exits with `1` on a missed
threshold or `2` on invalid input. The CSV audit assumes you verified that each
pair preserves the expected label. The synthetic generator checks its own
foreground pixels directly.

## Reproduce and review

```sh
python -m pip install -r requirements.txt
python experiment.py --check
python -m unittest discover -s tests -v
node --check app.js
```

Run `python experiment.py` to regenerate the browser data. Use `--seed` with
`--output` to explore a fresh run without replacing the default data.

[Research and prior art](docs/RESEARCH.md) · [Outcomes and checks](docs/PLAN.md) · [Paper direction](docs/PAPER.md) · [Research workflow](AGENTS.md)
