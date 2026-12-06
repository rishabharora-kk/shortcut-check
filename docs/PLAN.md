# Outcomes and review loops

The first release answers one question for an ML student or practitioner.
Can a controlled background change uncover an image-classifier failure and
become a repeatable regression check?

## Research loop

Check practitioner reports for a real symptom, then compare methods and
existing tools before expanding the scope. Madry Lab provides a closely related
benchmark and *Bag or Background?* provides a closely related interactive
experiment. That comparison moved this release toward replayable case IDs,
a failure export, and a thresholded evaluator for a user's own predictions.
[Research evidence](RESEARCH.md)

## Build loop

1. Generate more than 32 held-out pairs, preserve every foreground pixel across
   the swap, and run the same model specification with correlated and balanced
   background assignments. Require the baseline to flip on at least half of
   pairs and have at least 80% original accuracy. Require the balanced arm to
   exceed or meet 80% swapped accuracy, reduce flip rate by at least 20 points,
   and give up at most 10 points of original accuracy on the default seed.
2. Verify that a reader can choose a held-out case, change the selected model,
   and download the baseline's failed cases. Recompute the rates independently
   from the saved predictions. Show full denominators and call the score
   uncalibrated.
3. Give independent model outputs the same audit path. Verify that a consistently
   wrong prediction still counts as an error, duplicate case IDs fail, and
   exceeding either release threshold yields a nonzero exit status.

## Release review

On 6 December 2026, seed 42 passed exact regeneration of the 1,011,721-byte
artifact. SHA-256 `77ce764e0453bb850652187903b3962e52d3e0646b72513f01f34d4bbb205dab`.
An independent check recomputed both models' rates from the 36 pairs and
verified the CSV against those same IDs. Chrome checks covered desktop and
mobile, pointer and keyboard model selection, and empty or unavailable data.
The CLI tests covered exact threshold boundaries, stable errors, and duplicate
IDs. The GitHub workflow reruns the reproducibility and CLI checks on every
push and pull request.

Seeds 1, 7, 19, 42 and 314 cleared the synthetic gates. The live Pages demo
passed the same browser checks as the local server. The paired audit also
accepted outputs from a separate ResNet-50 run on 90 ImageNet-9 pairs.
[Independent benchmark, outputs, and reproduction](BENCHMARK.md)

## Next experiment

The primary goal is a reproducible empirical paper. The next unit checks
whether existing studies settle the model-selection question and whether
CORe50 can supply held-out objects and physical capture sessions. The research
review runs twice weekly. [Paper question, evidence gates, and schedule](PAPER.md)
