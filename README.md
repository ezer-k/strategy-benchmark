# Strategy benchmark

Compare how well different inference strategies answer the same prompt and how much time and compute each one uses.

![The runner executes each strategy on the same prompt. The experiment scores final answers, and the framework combines scores and metered usage in a CSV report.](docs/framework.svg)

## What the framework does

The [runner](src/strategy_benchmark/runner.py) gives each strategy the prompt and a [metered inference function](src/strategy_benchmark/metering.py). The [built-in strategies](src/strategy_benchmark/strategies.py) support two approaches.

- **Single model** makes one call.
- **Layered Mixture of Agents** generates drafts in parallel. A second round reviews all first-round drafts, then one model combines the revisions into a final answer.

The runner calls the experiment’s scorer and writes one CSV row per strategy with the answer, score, finish reason, call count, elapsed time, tokens, CPU seconds and PostgreSQL event IDs.

## Define an experiment

Choose the models and strategies, prepare the prompt and answer key, and write a scoring function. The scoring rule belongs to the experiment. Only the scorer receives the answer key.

```python
from strategy_benchmark.runner import run
from strategy_benchmark.strategies import single

def score(answer, expected):
    return int(answer.strip().casefold() == expected.casefold())

strategies = {"Small": single("qwen-0.5b"), "Large": single("qwen-3b")}
run("Which day follows Thursday? Give one word.", "Friday", strategies, score)
```

## Examples

The [Hebrew invoice experiment](experiments/invoice/README.md) compares five strategies on the same PDF. Follow the setup instructions to run it locally, see how the scorer checks 28 fields, and compare accuracy with token usage and CPU time.

The [Hebrew date experiment](experiments/hebrew_date/README.md) asks the same strategies to write a Python function and scores it against eight test cases in Docker.
