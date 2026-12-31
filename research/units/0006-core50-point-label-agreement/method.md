# Agreement on frozen RGB point labels

Unit 0005 found after scoring that several nominated object points appeared
to land on hands or background. Its score is label-contingent. Before another
mask comparison, test whether two blind RGB annotation passes agree on the
visible class at the exact same coordinates. Beijbom et al. describe paired
annotation at identical image coordinates with earlier labels hidden
(https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0130312).

Use official 128×128 RGB and depth archive indexes only to select lowest
shared numeric frame ID at least 50 for sessions 6 and 11 crossed with objects
23 and 43. These sessions and objects were not used for probe labels in units
0003–0005. Do not replace any missing or invalid pair. Keep source files in
scratch and assign opaque panels A–D by sorted session then object. Display
the original RGB with a 4× nearest-neighbor enlargement and coordinate ticks.

The lead first labels three clear visible surface points each as object, hand,
or unrelated background in every panel. Use zero-based integer (x,y), keep
all points distinct, and separate same-class points by at least eight pixels
in Chebyshev distance. Target centers at least two pixels inside their
surface. Leave a class short and state why if three valid points cannot be
chosen. Commit these nominations before generating any mask or score.

The reviewer sees the same original RGB frames with all 36 nominated
coordinates marked and assigned shuffled opaque point IDs. Each marker has a
small open center showing the original pixel and a number visible away from
the center. Hide the lead's class labels and the coordinate-to-class mapping.
The reviewer classifies the visible surface under each marker as object, hand,
background, or uncertain. Count uncertain and missing classifications as
disagreements. Save reviewer labels in a separate committed file before
computing agreement.

A point agrees only when the reviewer assigns the same class as the lead at
that exact coordinate. Require 33 of 36 agreements overall, at least 11 of
12 for each nominated class, and at least two of three in every frame/class
cell. A frame is complete only when all nine nominations are present with no
short class and all nine reviewer labels are present. Advance the point
protocol only if all four matched frames are complete and every agreement
threshold passes. Otherwise revise the display or annotation instructions and
keep disagreements.

The dataset provides 128×128 RGB crops, depth maps, and pre-tracking
350×350 crops (https://vlomonaco.github.io/core50/#download). This unit uses
the 128×128 RGB pixels as distributed. It does not infer whether two annotators
share a systematic visual error and it does not evaluate a segmentation mask.

Run python research/units/0006-core50-point-label-agreement/run.py --prepare
<scratch> to verify source members and create the RGB-only preview. After the
lead commits probes, use --review-sheet <scratch> to make the blinded marker
view. Commit reviewer_labels.json before running --score <scratch>. The result
records source hashes, annotation hashes, all 36 class comparisons, confusion
counts, per-frame/per-class agreement, and gate metrics. Have the reviewer
independently recompute all comparisons and verify the labels were hidden.
