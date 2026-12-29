# Strategy benchmark

Compare one model with voting and a small Mixture of Agents on the same tasks. Each run produces a score, response time and resource totals backed by event IDs from [Grid metering](https://github.com/ezer-k/grid-cloud-metering-prototype).

```mermaid
flowchart LR
  T[Task prompt] --> S[Strategy]
  S --> E[Metered model or function]
  E --> L[(PostgreSQL ledger)]
  S --> C[Independent scorer]
  G[Expected answer] --> C
  L --> R[Experiment report]
  C --> R
```

## Run the demo

Use Python 3.14+, Git, and a reachable PostgreSQL instance. If needed, start one using the [Grid metering instructions](https://github.com/ezer-k/grid-cloud-metering-prototype#setup). The benchmark initializes its own schema. The database user needs permission to create it.

From the root of this repository:

```sh
git clone https://github.com/ezer-k/grid-cloud-metering-prototype.git .metering
git -C .metering checkout 98bf0503393866074fd50c0ba08ae7fdf8018d06
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install -e .metering -e .
cd .metering
bash scripts/download.sh qwen-0.5b smollm2-1.7b
cd ..
export DATABASE_URL=postgresql://grid:grid-dev-only@127.0.0.1:15432/grid
strategy-benchmark run --tasks examples/invoices.json \
  --strategies examples/strategies.json --scorer invoice-fields-v1
```

The pinned Grid metering revision is in [PR #1](https://github.com/ezer-k/grid-cloud-metering-prototype/pull/1). The sample has five synthetic invoices, including the 37-field Hebrew invoice from the handoff. For repeated sampling across the same tasks, add `--repetitions 3`. The sample strategies call models serially. The layered MoA example runs the proposers in each layer concurrently. Each call starts and stops a local server, and the report includes that time.

## Use another task, strategy or scorer

A task suite is a JSON array. Each task has an `id`, a `prompt` or `prompt_file`, an `expected` answer or `expected_file`, and an optional `format` (`text` or `json`). Paths are relative to the task suite. See [the text example](examples/text.json) for a second task type.

```sh
strategy-benchmark suggest --tasks examples/invoices.json --models qwen-0.5b smollm2-1.7b
strategy-benchmark run --tasks examples/text.json --scorer exact
```

Omit `--strategies` to run a suggested plan. Built-in strategies include `single`, `vote`, `mixed_vote` and `aggregate`. A JSON plan can override the models, seeds, temperature, and token limits. Supply additional model aliases with `--models`. The metering repository also supports downloading `qwen-3b`.

The [Python contracts](src/strategy_benchmark/contracts.py) accept an importable `module:callable` for either a strategy or a scorer. A strategy sees the task prompt and metadata, and can spend metered model and trusted function calls through its runtime. The independent scorer receives the expected answer. Built-in scorers cover exact matches, nested JSON fields and versioned invoice normalization. Voting requires a strict majority across all requested samples per field. Missing fields, invalid samples and ties can leave a field unanswered. Extra fields reduce the extraction score.

## Run layered MoA

Download all three models in the metering checkout, then run the same invoice suite with the layered plan:

```sh
bash .metering/scripts/download.sh qwen-0.5b smollm2-1.7b qwen-3b
strategy-benchmark run --tasks examples/invoices.json \
  --strategies examples/moa-strategies.json --scorer invoice-fields-v1 \
  --context-size 8192 --threads 2
```

Mixed-MoA and Self-MoA both use two parallel layers with three proposals and the same final Qwen 3B model. Each layer gets the original prompt and the previous layer's raw answers. The control makes just one Qwen 3B call with the same final sampling parameters. Set `parallelism` to 1 in the plan if the host cannot keep three model processes in memory.

## Read the results

See [the first live pilot](examples/first-live-pilot.md) and [the layered MoA experiment](examples/layered-moa-pilot.md) for measured examples.

Each run directory contains:

| File | What it shows |
|---|---|
| `report.md`, `summary.csv` | Score, score spread, latency and mean resource use per strategy |
| `runs.csv` | Per-task scores and resource totals |
| `runs.jsonl` | Run details, individual attempt status and original ledger event IDs |
| `plan.json` | Task hash, strategy and scorer fingerprints, pinned model hashes and repository revisions |

Each task run has equal weight in the mean score. The default output cap is 512 tokens per call, and truncated calls are reported separately. Infrastructure failures keep their resource rows and return a nonzero CLI status after reports are written. An answer that runs successfully but fails scoring is an experimental outcome.

Elapsed response time is measured separately from summed attempt durations. CPU and measured token counts come from both successful and failed terminal events. Missing token metrics are flagged and incomplete means are blank. Energy is modeled, and the per-attempt baseline can overlap when there is concurrent work. Pricing lives outside this experiment.

The source ledger and JSON reports can contain prompts, answers and expected values in score breakdowns. The example inputs are synthetic.

```sh
python -m unittest discover -s tests -v
python examples/replay_handoff.py
```

The replay reproduces historical **20/37** single-model and **22/37** plurality scores with **one invalid sample out of 15**. It uses the original scoring and tie rules on saved answers. The live benchmark uses the rules above and can produce different scores.
