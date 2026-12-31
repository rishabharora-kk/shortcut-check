# Research direction and review cadence

## Paper question

Can a paired background-swap test choose a classifier mitigation that transfers
to a real capture session better than ordinary validation accuracy or the
published background gap? The current bottle-and-can experiment is a sanity
check for the harness. The proposed contribution is evidence about **model
selection**, including cases where a synthetic test selects the wrong model.

The broad result that synthetic robustness may fail to transfer is established.
Xiao et al. already compare same-class and random-background composites. Taori
et al. study artificial-to-natural shift transfer. Vendrow et al. show that
counterfactual editors can introduce additional shifts. Li et al. directly
compare shortcut mitigation methods using BG-Gap and other out-of-distribution
evaluations. The narrower selection question needs a targeted literature check
before the results can support a novelty claim. [Backgrounds Challenge](https://arxiv.org/abs/2006.09994) · [Natural distribution shifts](https://papers.neurips.cc/paper_files/paper/2020/hash/d8330f857a17c53d217014ee776bfd50-Abstract.html) · [Dataset Interfaces](https://arxiv.org/abs/2302.07865) · [A Whac-a-Mole Dilemma](https://openaccess.thecvf.com/content/CVPR2023/html/Li_A_Whac-a-Mole_Dilemma_Shortcuts_Come_in_Multiples_Where_Mitigating_One_CVPR_2023_paper.html)

## First go/no-go experiment

1. Audit a small CORe50 subset. Its 50 physical objects were recorded in 11
   sessions. Check access, usage terms, available masks, and enough distinct
   objects per class before training. Hold out both physical object IDs and
   capture sessions. Natural capture also changes pose and lighting. Treat
   that condition as joint shift. [CORe50 dataset and baselines](https://vlomonaco.github.io/core50/)
2. Compare three equal-budget training arms with the same backbone and
   objects: ordinary training, balanced replacement backgrounds, and foreground
   cropping. Match foregrounds in the synthetic validation pairs. Include an
   unchanged image and a same-family edit through the same compositor as
   controls. Freeze the splits, sampling, scoring rules, and seeds before
   inspecting the natural test results.
3. Select an arm using ordinary validation accuracy, the published background
   gap, and a paired failure rule. The third rule subtracts the number of
   correct-to-wrong changes from unedited to sham from the number from unedited
   to cross-background, then divides by the total number of base images.
   Prefer lower values among arms meeting the same validation-accuracy floor.
   Report accuracy as well as stability. The primary outcome is selection
   regret, measured as the best eligible arm's natural test accuracy minus the
   selected arm's natural test accuracy. Report denominators and uncertainty
   clustered by physical object. Treat adjacent video frames as repeated
   measurements of the same objects.

The official frame-count files were fetched and checked. They cover 50 physical
objects across all 11 sessions, with 164,866 RGB frames and 164,606 depth
frames. Match actual RGB and depth filename IDs before sampling. The official
RGB archive advertises byte ranges and is 5.89 GB, so a small pilot can start
with a few ZIP members. The primary host publishes the archive over HTTP.
Range reads decoded one 128×128 session-1 RGB frame and one depth frame. These
were access checks. The frozen feasibility unit checks six matched frame IDs
in different sessions. [Frozen readiness method](../research/units/0002-core50-readiness/method.md)
[Official CORe50 data and manifest](https://vlomonaco.github.io/core50/#download)

The depth-only rule failed the frozen [object-isolation check](../research/units/0003-core50-object-probes/method.md).
Two of six frames passed, below the threshold of five. The rule retained 13
of 18 object probes, 13 of 18 hand or arm probes, and zero of 18 unrelated
background probes. The points came from two objects in three previously
sampled sessions. Validate a hand-aware mask on new frames before running the
model-selection comparison. [Recorded result](../research/units/0003-core50-object-probes/result.json)

On six frames from new recordings, a fixed RGB filter improved the pass count
from two to four, below the required five. It reduced retained hand probes
from nine to one out of 18 and preserved all 13 object probes kept by the
depth-only mask. Both remaining failures were in session 8, where the depth
mask kept one of three object probes for each object. The next mask check
needs to address object coverage before the model-selection comparison.
[Paired audit](../research/units/0004-core50-color-filter/result.json)

On six new session and object pairs, the p70 depth mask with the frozen RGB
filter made no change to probe decisions. Both p70 and p80 passed two of six
frames. After scoring, RGB review found several likely mislabeled object
points. The structural annotation count does not establish valid labels, so
these measurements cannot support a reliable p70 effect or object-isolation
claim. Rework annotation quality before interpreting another mask comparison.
[Recorded result](../research/units/0005-core50-p70-color-filter/result.json)
[Independent review](../research/units/0005-core50-p70-color-filter/review.json)

A separate RGB-only labeling check on four unused captures did not meet its
agreement gate. Two Codex annotation passes agreed at the exact same pixel on
31 of 36 points, below 33. Hand labels agreed on eight of 12 points, and one
frame/class cell reached only one of three. Keep all labels and disagreements.
Revise the display or annotation instructions and retest reliability before
treating sparse probes as mask-quality evidence. Agreement between these two
model passes does not establish ground truth.
[Agreement result](../research/units/0006-core50-point-label-agreement/result.json)
[Independent review](../research/units/0006-core50-point-label-agreement/review.json)

Advance toward a paper only if the pilot identifies a specific, defensible
result beyond the published background gap. A positive result needs replication
with a second capture source or independently selected setting and a second
backbone. A negative result can motivate a paper if it repeatedly exposes a
practical failure of existing selection rules. Freeze an effect target and
analysis before running the full benchmark. Archive every arm and seed.

## Publication and competition

| Publication review | Competition review |
| --- | --- |
| A precise claim against the closest literature. Comparable baselines, held-out objects and sessions, uncertainty, negative evidence, and a reproducible artifact. | Confirm the contest's entry and prior-work rules. Show one real failure and what the tool does about it in 60 seconds. Document the Codex contribution and give judges a working link. |
| Evidence should survive an independent rerun. A clear result matters even when the mitigation fails. | The working prototype, clarity, and usefulness remain separate signals. OpenAI Build Week explicitly also evaluated implementation and design. GFG's prize rubric is unconfirmed. |

[GFG programme](https://www.geeksforgeeks.org/build-with-codex) · [Comparable OpenAI Build Week rules](https://openai.devpost.com/rules)

## Schedule

Reviews run Mondays and Thursdays at 19:00 India time. Monday's usual output is
one frozen hypothesis, source check, or experiment. Thursday's is independent
review of the result and a keep, revise, or stop decision. Some units may need
more than one slot. The first review checks novelty and dataset feasibility
before committing to the larger benchmark.
