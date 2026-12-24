# CORe50 p70 depth mask with frozen RGB rejection

Unit 0004 tested two fixed RGB hand-color rules within an 80th-percentile
depth mask. Across six frames from sessions 2, 4, and 8 and objects 22 and 42,
it raised the passing-frame count from two to four, reduced hand probes kept
from nine of 18 to one, and preserved 13 of 18 object probes. Both failures
were session 8 frames that kept just one of three object points. This is the
specific reason to lower the depth percentile. It is a hypothesis to test on
new data, not a claim that p70 will improve.

Use sessions 1, 5, and 9 crossed with objects 24 (can) and 44 (cup), all
unused in the earlier probe units. For each combination choose the numerically
lowest frame ID at least 50 present in both official 128 by 128 RGB and depth
archives. Use no replacements for missing pairs, wrong dimensions, or invalid
depth. Assign opaque IDs D, A, F, B, E, C in ascending session and object
order. Source assets stay in local scratch. Prepare and label the six original
RGB images with coordinate ticks, ascending opaque IDs, and no depth,
filenames, predictions, or mask overlays.

The lead labels three definite interior pixels each for object, hand or arm,
and unrelated background. Coordinates are zero-based (x, y), with x as column.
Points are distinct, and points within each class are at least eight pixels
apart in Chebyshev distance. Target locations at least two pixels inside a
region. Record a reason for any short class and leave it short. Commit the
probe annotations before measuring masks on these frames.

For each frame compute the same grayscale depth masks from unit 0004 at
linear percentiles 80 and 70 over alpha-positive depth pixels, inclusive at
the percentile. Apply exactly the same two fixed 8-bit RGB rejection rules
from [Kovac, Peer, and Solina (2003), section I.A](https://citeseerx.ist.psu.edu/document?doi=05cdcec7ff0d97049b7502cfbeb3dc747f97dddd).
The only changed input to the treatment mask is the depth percentile. The
paired comparator is p80 plus the RGB rejection rule. Retain decisions and
per-frame results for both masks.

A frame passes if at least two of three object probes are kept, at least two
of three hand or arm probes are rejected, and at least two of three unrelated
background probes are rejected. Missing pairs, dimensions, fully invalid depth,
or short annotations cannot pass. Advance the p70 approach only if all six
pairs are valid and fully annotated, p70+RGB passes at least five frames and
beats p80+RGB by at least one passing frame, loses at most one aggregate
object point versus p80+RGB, retains at most three of 18 hand points, and at
most three of 18 background points. Otherwise preserve the measured result
and revise.

Run python research/units/0005-core50-p70-color-filter/run.py --prepare <scratch>
to verify paired archive members and make the RGB-only sheet. After the probe
commit, run --score <scratch>. Record the archive identities, source paths and
hashes, frozen probe digest, both percentile values, both mask hashes and every
per-point decision in result.json. Reproduce the decisive paired comparison
in an independent reviewer. Keep the prior official model and dataset inputs
unmodified; do not fit new parameters on these six frames.

These six pairs come from new CORe50 sessions and physical objects, but remain
from the same dataset. Sparse probes do not establish silhouette accuracy,
new-person performance, or model-selection transfer. p70 was chosen after
observing unit 0004, so this test measures its performance on the frozen
untested cases only.
