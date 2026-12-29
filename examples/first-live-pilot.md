# First live pilot

Five synthetic invoice tasks and one repetition per strategy. All 20 runs were scored. The ledger contained 80 distinct start and terminal events for 40 inference attempts.

| Strategy | Mean score | Mean wall time | Mean tokens | Mean CPU time | Mean modeled energy | Invalid final answers | Truncated calls |
|---|---:|---:|---:|---:|---:|---:|---:|
| small-single | 55.9% | 1.72 s | 398 | 4.31 s | 0.0519 Wh | 1 | 0 |
| medium-single | 52.7% | 5.58 s | 509 | 14.69 s | 0.1753 Wh | 2 | 1 |
| medium-vote-3 | 53.7% | 15.48 s | 1483 | 41.10 s | 0.4898 Wh | 0 | 1 |
| two-proposers | 44.8% | 17.48 s | 1898 | 47.28 s | 0.5615 Wh | 2 | 1 |

The small single model led on this suite. Voting improved slightly over the medium model alone. The ensemble spent more and scored lower. Each task carries equal weight in the mean. All strategies scored zero on invoice-04 due to answer format or content. Three calls hit the 512-token cap on invoice-01. Calls ran serially on CPU with three threads and included a fresh model server per call. Treat this as a functional pilot on the selected models and prompts.

Run `01a2c0c2-670e-764d-9b8b-7571114e8a6e` at 2026-12-29T07:44:55.566493+00:00.
Benchmark commit `6a1c21e57c084a74225fd1f030234bb0bf881714`. Metering commit `151e3ff289dade2a8abc3b7e54e3ca3a366c32c8`.
Task suite SHA-256 `e9a2d4c654a8c7460258e7485d2926765b3353e7ff0212b3b90581465766fdb0`. Scorer SHA-256 `67c88d78ee8df439634510d603b13200325ee32ab61dd7cb5b0d10beabd0520a`.
