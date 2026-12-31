# What’s today’s Hebrew date?

Can several drafts of a Python function improve on a single answer? The [prompt](prompt.txt) asks for today’s Hebrew date or the Hebrew equivalent of a supplied date. The caller tells the function whether sunset has passed.

![Checks passed out of eight. The best single model scored 1, Mixed-MoA scored 4 and Self-MoA scored 8. One Self-MoA draft already passed every check.](benchmark.svg)

## Results on one task

| Strategy | Checks passed | Calls | Seconds | Tokens | CPU seconds |
|---|---:|---:|---:|---:|---:|
| Qwen 0.5B | 0/8 | 1 | 15 | 414 | 21 |
| SmolLM2 1.7B (truncated) | 0/8 | 1 | 123 | 1,005 | 204 |
| Qwen 3B | 1/8 | 1 | 40 | 321 | 55 |
| Mixed-MoA | 4/8 | 7 | 401 | 5,488 | 736 |
| Self-MoA | **8/8** | 7 | 888 | 3,847 | 1,751 |

**One of the first three Self-MoA drafts already passed all eight checks.** The final answer kept the working solution. This example leaves open how much the review rounds added beyond sampling Qwen 3B several times.

Mixed-MoA handled supplied dates before sunset but failed when called without a date or after sunset. It used more tokens than Self-MoA yet consumed less than half the CPU time.

The single-model pilot and the two [MoA strategies](../../src/strategy_benchmark/strategies.py) used the same prompt. Each MoA model reviews all three drafts, then Qwen 3B combines the three revisions. We scored intermediate answers separately using the metering logs. The models never saw the scores.

## Scoring

One point per correct `(year, Hebrew month name, day)` tuple, up to **8**. The [checker](check.py) fixes today to April 22, 2024. It tests today before and after sunset, Adar in ordinary and leap years, the transition to Adar II and both sides of Rosh Hashanah. Ignoring sunset costs three points. The [answer key](benchmark.py) stays outside the container.

## Run locally

Use the [model and PostgreSQL setup](../invoice/README.md#run-locally) through the DATABASE_URL export. Skip Poppler and the invoice command. With Docker running, from the repository root:

```sh
python -m pip download --only-binary=:all: -d out/wheels pyluach==2.2.0
docker build -t hebrew-date-check -f experiments/hebrew_date/Dockerfile out/wheels
TEST_HEBREW_DATE=1 python -m unittest discover -s tests
python -u experiments/hebrew_date/benchmark.py > results.csv
```

Each answer runs in a fresh non-root container with no network or host mounts, a read-only filesystem, 128 MiB of memory and a three-second execution limit. Use a disposable machine for untrusted code. The CSV times cover inference and exclude grading.
