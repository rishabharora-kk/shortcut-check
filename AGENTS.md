# Shortcut Check research workflow

The goal is a submission-quality empirical ML paper. Track contest eligibility
and demo quality separately in [the paper brief](docs/PAPER.md). The twice-weekly
Codex heartbeat starts work here. Research units under `research/units/` are
the queue and the research record. GitHub CI checks the record on every push.

## Act on one unit per wake

1. **Lead.** Run `git status --short --branch` and `python research_gate.py`.
   Reconcile any existing local changes and read the oldest protocol without a
   review. If there is no pending unit, choose the smallest experiment or
   prior-art question that could change the current paper decision. For a new
   protocol, give a scout a bounded research question and a source check. Use
   the scout's evidence to define the hypothesis, conditions, checks, failure
   outcome, and artifact paths. Commit the protocol before confirmatory runs.
2. **Builder.** Delegate a frozen unit to an implementer with the exact check,
   permitted paths, inputs, and expected outputs. Only the builder edits the
   unit's implementation. The builder runs the check, records literal output
   and paths, and hands them back without committing. The lead keeps source
   assets in scratch unless their provenance and use permit publication.
3. **Reviewer.** Use a different agent in a read-only role. Give it the frozen
   commit, inputs, the artifacts, and the pass/fail check. It independently
   reruns or recomputes a decisive check and looks for leakage, unfair
   comparisons, unexplained exclusions, and unsupported claims. The lead
   records the review and chooses `advance`, `revise`, or `stop`. Keep failed
   results. A revised confirmatory check or split needs a new unit ID.
4. **Check and land.** Commit the checked raw evidence locally. Then run
   `python research_gate.py`, the relevant tests, and `git diff --check` before
   committing the review and pushing them together. Check the ensuing CI run.
   If agent usage limits or missing inputs block a role, checkpoint any safe,
   reproducible work and leave that unit pending. Never substitute the builder
   for an independent reviewer. Resume the earliest actionable unit next wake.

## Research records

- `research/units/<id>/protocol.json` holds `stage` (`exploratory` or
  `confirmatory`), `question`, and a `checks` object. Each named check has an
  `op` (`>=`, `<=`, or `==`) and numeric `value`. Use `method.md` for exact
  sample IDs, rationale, output paths, and commands. Both files freeze together.
- `research/units/<id>/review.json` holds the frozen `protocol_commit`, distinct
  `builder` and `reviewer`, `decision`, `notes`, measured `metrics`, and
  `evidence` mapping repo-relative paths to SHA-256. A confirmatory result's
  evidence must have been absent at the freeze commit. Put exploratory or
  retrospectively reviewed results under `stage: exploratory` and date them.
- The gate verifies frozen protocol contents, local evidence bytes and the
  numerical conditions for `advance`. The reviewer checks research judgment,
  source rights and whether the recorded values actually follow from the data.

Keep work within this project. Use public inputs and available local compute.
The project's automation can conduct research, run experiments, and push
verified work to this repository. Get approval before spending, recruiting
participants, contacting anyone, or submitting to a paper venue or competition.
