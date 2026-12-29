# Hebrew invoice extraction

Can three small models working together extract more fields from [one invoice](invoice.pdf) than the best model alone?

[The experiment](invoice.py) extracts the PDF text once and appends it to the [instructions](prompt.txt). The [benchmark framework](../README.md) runs five strategies on that same prompt. Only the scorer sees the [28 expected values](expected.json).

![Three single models and two layered strategies make 17 metered calls on one invoice.](../docs/benchmark.svg)

## One run on Ubuntu

| Strategy | Fields correct | Calls | Seconds | Tokens | CPU seconds |
|---|---:|---:|---:|---:|---:|
| Qwen 0.5B (truncated) | 8/28 | 1 | 24 | 1,594 | 133 |
| SmolLM2 1.7B | 5/28 | 1 | 71 | 1,788 | 322 |
| Qwen 3B | 14/28 | 1 | 67 | 1,219 | 342 |
| Mixed-MoA | **16/28** | 7 | 499 | 13,968 | 2,158 |
| Self-MoA | 15/28 | 7 | 577 | 13,352 | 3,202 |

On this invoice, Mixed-MoA got two more fields right than Qwen 3B alone and one more than Self-MoA. It used about 11.5× as many tokens as Qwen 3B alone. **Every strategy missed the ₪239 total.**

Timing includes model startup and shutdown. Tokens include input and output.

## How it works

Both [Mixture of Agents](https://www.together.ai/blog/together-moa) strategies use two successive rounds of three parallel drafts. Each model sees the invoice and all drafts from the previous round. Qwen 3B synthesizes the final answer. Mixed uses all three models per round. Self samples Qwen 3B three times with different seeds.

Each correct field earns one point. Item order and date formats matter. Extra fields earn nothing. JSON mode constrains syntax only. If the final call hits 768 output tokens, the scorer keeps readable fields and the CSV flags the answer as `length`.

## Run locally

Requires Python 3.14+, Poppler (`pdftotext`) and [PostgreSQL](https://github.com/ezer-k/grid-cloud-metering-prototype#setup) with schema creation privileges. From the repo root, install Grid with the [JSON mode and timeout patch](../grid.patch).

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
