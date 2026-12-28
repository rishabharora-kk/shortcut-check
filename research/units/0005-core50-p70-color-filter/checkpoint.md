# Checkpoint

On 24 December 2026 the p70 protocol was frozen at commit
b11c4f20f4194d0feef117ba9c54bfcfc3b215af. No source frames were prepared,
no probes were annotated or scored, and no result is recorded.

The required builder and independent reviewer roles could not start archive
preparation in this wake. Their delegated sessions failed with the available
remote-agent model compatibility error (gpt-6.2-sol is unsupported for this
Codex account). One builder left an incomplete runner containing unit 0004
constants. It was removed so the next builder can start from the frozen spec
and reuse the verified unit 0003/0004 archive reader.

Resume unit 0005 with a distinct builder and independent read-only reviewer.
Required samples are sessions 1, 5, and 9 crossed with objects 24 and 44,
using the lowest matching frame ID at least 50. Label RGB-only previews, commit
probes before scoring, then independently recompute both p70+RGB and p80+RGB.

## Resumption

On 28 December 2026 a supported builder completed official range acquisition,
the RGB-only preview, and the frozen paired p70/p80 measurement. A different
reviewer independently recomputed all point decisions from the validated PNG
inputs. Both arms passed two of six frames and the p70 filter did not improve
a probe decision. Post-score RGB review found several likely mislabeled object
points, so the structural annotation-completeness count is not semantic
validation. See result.json and review.json. The unit decision is revise.
