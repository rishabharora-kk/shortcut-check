# Independent review of the exploratory pilot

This protocol records an exploratory check from before the research gate was
introduced. It uses [the logged method](../../../docs/BENCHMARK.md) and
[the committed prediction CSV](../../../data/imagenet9-pilot.csv). The
builder reproduced the CSV from inference twice and recorded the output hash.

The reviewer should independently score the paired rows and verify 90 unique
foreground IDs and ten examples per class. Check the CSV against the recorded
rerun hash and run the published audit command with both thresholds to verify
exit 1. Review whether the labels and one-model scope support the stated
conclusion. A successful result advances the fixture and audit method.

Status at the first scheduled wake on 7 December 2026: independent agent
review was requested. The reviewer hit its usage limit. The unit remains
pending and is available for a later review.
