# CORe50 archive and mask feasibility

Use the official 128×128 RGB and depth ZIPs from the [CORe50 download page](https://vlomonaco.github.io/core50/#download). Use range reads to fetch the ZIP directories and the necessary members where supported. Keep downloaded data out of Git.

Use objects `o21` (can) and `o41` (cup) in sessions `s3`, `s7`, and `s10`.
For each of the six object/session combinations, select the numerically lowest
frame ID present on both sides. Confirm equal 128×128 dimensions. Produce a
binary foreground candidate from valid grayscale depth pixels with value
greater than or equal to the 80th percentile of valid pixels. A mask passes
the feasibility check if it occupies 5–80% of the frame and contains at least
one pixel in the central 32×32 square. These are checks for gross failure and
coverage. Visually review the chosen masks for the next protocol.

Record six keys, both source filename IDs, source archive identity and each
mask result in `research/units/0002-core50-readiness/result.json`. Record archive
access failures as evidence if the decodes cannot run. In either case, have a
separate reviewer recompute counts or reproduce the access failure. This is
a data feasibility unit. The images and sessions remain outside mitigation
accuracy reporting until a separate training and holdout protocol is frozen.
