# CORe50 depth mask with a fixed RGB rejection rule

The depth-only rule passed two of six frames in unit 0003. All four failures
kept too many holding-hand probes. The [official CORe50 approach](https://vlomonaco.github.io/core50/#object-segmentation)
adds a trained hand classifier. Its [published implementation](https://github.com/giacomobartoli/core50_segmentation/tree/d02b04b76bc58b299491a5268170b2674d79a601)
uses serialized Python models, with training annotations in the benchmark
test sessions. This unit uses a published, training-free color rule as a
small feasibility check. It does not run the official mask pipeline.

Use original 128 by 128 RGB and depth members in the two official archives
from unit 0003. Cross sessions 2, 4, and 8 with objects 22 and 42, the next
numbered can and cup. These object IDs and sessions were outside earlier
probe units. In each combination choose the lowest numeric shared frame ID
of at least 50; do not replace missing or invalid pairs. Assign D, A, F, B,
E, C in ascending session and object order. Keep the raw assets outside Git.
Render the original RGB frames with coordinate ticks, opaque IDs in ascending
order, and no depth, filenames, predictions, or mask overlays for annotation.

The lead labels three definite interior points per class (object, hand or
arm, unrelated background). Use integer zero-based (x, y) coordinates, all
distinct and separated within each class by at least eight pixels of
Chebyshev distance. Visually target at least two pixels inside each region.
Record a reason for any short class and leave that class short. Commit
probes.json before calculating the real-frame masks or their scores.

Baseline: linear 80th percentile of grayscale depth among alpha-positive
pixels, keeping valid pixels at or above the threshold. Filtered: start with
the same mask and subtract pixels matching either of the two fixed raw
8-bit RGB rules from [Kovac, Peer, and Solina (2003), section I.A](https://citeseerx.ist.psu.edu/document?doi=05cdcec7ff0d97049b7502cfbeb3dc747f97dddd).
For the first branch require R > 95, G > 40, B > 20, channel range > 15,
absolute R minus G > 15, R > G and R > B. For the second branch require
R > 220, G > 210, B > 170, absolute R minus G <= 15, R > B and G > B.
Use signed arithmetic and apply no dilation, color correction, training, or
additional processing. This is an appearance heuristic, contingent on
lighting, complexion, and object color.

For each arm a frame passes if at least two of three object points are
kept, at least two of three hand points are rejected, and at least two of
three background points are rejected. A missing match, wrong size, entirely
invalid depth frame or short annotation cannot pass. Matched frames count
valid RGB-depth pairs as in unit 0003. Advance only with six valid pairs and
six complete annotations, at least five filtered frame passes, at least
one more pass than baseline, and at most one aggregate object probe lost
relative to baseline. Otherwise keep the evidence and revise.

Run python research/units/0004-core50-color-filter/run.py --prepare <scratch>
for acquisition and the RGB sheet, then --score <scratch> after the probe
commit. Record ZIP identities, precise member paths and PNG SHA-256s, the
probe digest, per-frame thresholds, probe decisions, totals and gate metrics
in result.json. Independently reproduce the member selection and paired
probe result. Treat a source access failure as a pending checkpoint.

These six frames assess local feasibility on new CORe50 recordings from
the same dataset. The point scores do not establish silhouette accuracy,
cross-person validity, or model-selection transfer.
