# What’s today’s Hebrew date?

Can a model write a working Python function for today’s Hebrew date? Does combining drafts help?

The [prompt](prompt.txt) lets the model use PyLuach for conversion. The caller supplies the sunset flag so the function needs no coordinates or network. Each of the three single models, Mixed-MoA and Self-MoA gets the same task.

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

## Single-model pilot

On one run with the linked prompt, Qwen 3B passed **1/8**. It always converted today, even when given another date or asked for the date after sunset. Qwen 0.5B and SmolLM2 1.7B both scored **0/8**. SmolLM2 reached the 768-token limit. The two MoA strategies have yet to be tested on this task.
