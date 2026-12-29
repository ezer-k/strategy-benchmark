# Strategy benchmark

Can three small models extract more fields from [one Hebrew invoice](experiments/invoice.pdf) together than the best model alone? Compare accuracy, time and compute on the same input.

![The invoice experiment prepares one prompt and checks five final answers. The framework runs three single models and two layered strategies, metering all 17 calls.](docs/benchmark.svg)

**[Experiment](experiments/invoice.py)** — extracts PDF text once, sets the [prompt](experiments/prompt.txt), chooses models and scores each answer against [28 fields](experiments/expected.json). Only the scorer gets the answer key.

**[Framework](src/strategy_benchmark)** — runs each strategy, meters calls with Grid and writes one CSV row per strategy. To try another task, supply a new prompt, answer key and scorer.

## One local run

| Strategy | Fields correct | Calls | Seconds | Tokens | CPU seconds |
|---|---:|---:|---:|---:|---:|
| Qwen 0.5B (truncated) | 6/28 | 1 | 49 | 1,594 | 92 |
| SmolLM2 1.7B | 6/28 | 1 | 124 | 1,778 | 234 |
| Qwen 3B | 14/28 | 1 | 90 | 1,219 | 174 |
| Mixed-MoA | 14/28 | 7 | 1,372 | 14,473 | 2,713 |
| Self-MoA | **17/28** | 7 | 1,683 | 13,460 | 3,328 |

Self-MoA gained three fields over Qwen 3B alone by formatting both dates correctly and including the model number in the product description. **Every strategy missed the ₪239 total.** This is one example on two CPUs, including model startup and shutdown. Tokens include input and output.

Both [Mixture of Agents](https://www.together.ai/blog/together-moa) strategies use two parallel rounds of three drafts. Each model sees the invoice and all drafts from the previous round. Qwen 3B synthesizes the final answer. Mixed uses all three models per round. Self samples Qwen 3B three times with different seeds.

Each correct field earns one point. Item order and date formats matter. Extra fields earn nothing. JSON mode constrains syntax only. If a call hits 768 output tokens, the scorer keeps readable fields and the CSV flags the final answer as `length`.

## Run locally

Requires Python 3.14+, Poppler (`pdftotext`) and [PostgreSQL](https://github.com/ezer-k/grid-cloud-metering-prototype#setup) with schema creation privileges. From the repo root, install Grid with the [JSON mode and timeout patch](grid.patch).

```sh
git clone https://github.com/ezer-k/grid-cloud-metering-prototype.git .metering
git -C .metering checkout 98bf0503393866074fd50c0ba08ae7fdf8018d06
git -C .metering apply ../grid.patch
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install -e .metering -e .
bash .metering/scripts/download.sh qwen-0.5b smollm2-1.7b qwen-3b
export DATABASE_URL=postgresql://grid:grid-dev-only@127.0.0.1:15432/grid
python -u experiments/invoice.py > results.csv
```

The CSV includes the raw answers and PostgreSQL event IDs. Run `python -m unittest discover -s tests` without models or a database.
