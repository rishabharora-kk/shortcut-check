# CORe50 object isolation on sparse RGB probes

The previous audit checked area and center coverage and found visible hand and
background retention. The [official CORe50 method](https://vlomonaco.github.io/core50/#object-segmentation)
uses depth and a separate hand classifier. Its [linked implementation](https://github.com/giacomobartoli/core50_segmentation/tree/d02b04b76bc58b299491a5268170b2674d79a601)
does not supply reference masks for our six capture combinations. Test the
existing depth-only rule before investing in a background-swap benchmark.

Use the official 128 by 128 RGB and depth ZIPs and the same six combinations,
sessions 3, 7, and 10 crossed with objects 21 (can) and 41 (cup). For each
combination choose the numerically lowest frame ID at least 50 present in both
ZIPs. No replacement, including for missing frames or invalid dimensions.
Keep raw assets and rendered previews in local scratch. Assign opaque IDs
D, A, F, B, E, C to the six combinations in ascending session and object
order. Show the annotator only the original RGB frames in ascending opaque
ID order, with coordinates and no depth, masks, or member paths.

The lead labels three clear interior pixels each for the object, holding
hand or arm, and unrelated background, using the RGB previews only. Use
zero-based integer coordinates in (x, y) order, where x is column and y is
row. Visually target points at least two pixels inside their region. Require
all points to be distinct and points of the same class to be at least eight
pixels apart in Chebyshev distance. Record any uncertainty by leaving the
affected class short, with a reason. Commit all probe coordinates and
ambiguity notes in probes.json before the builder computes masks or scores.
A short annotation, missing pair, bad dimension, or wholly invalid depth
frame cannot score a frame pass.

Use the unit-0002 rule. Convert depth to RGBA and then grayscale. Among pixels
with alpha greater than zero, use the linear 80th percentile. Keep valid
pixels greater than or equal to that threshold. A frame passes if the mask
keeps at least two of three object probes, rejects at least two of three
hand or arm probes, and rejects at least two of three background probes.
Advance the depth-only rule if all six valid pairs are available and fully
annotated and at least five frames pass. Otherwise revise the masking
approach and preserve the per-category counts and failures.

Run from the repository with the dependencies recorded in unit 0002.
Use python research/units/0003-core50-object-probes/run.py --prepare <scratch>
to obtain the matched source members, manifest, and RGB-only sheet. After
the annotations are committed, run the same command with --score <scratch>.
Record the source members and SHA-256 hashes, probe manifest digest, depth
thresholds, each point decision, category retention totals and gate metrics
in result.json. Record access errors as a pending checkpoint. A separate
reviewer independently recomputes member selection and decisive scores.

These are sparse local checks on two objects and three capture sessions.
The frames are later than the exploratory frame 000 within those same
recordings. These results do not estimate silhouette accuracy, independent
capture generalization, or mitigation performance.
