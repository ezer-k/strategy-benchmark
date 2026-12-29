# Strategy benchmark

Compare how well different inference strategies answer the same prompt and how much time and compute each one uses.

[Run the Hebrew invoice example →](experiments/invoice/README.md) · Setup, scoring and results from five strategies

```mermaid
flowchart LR
    subgraph Experiment
        P[Prompt]
        K[Answer key]
        S[Scorer]
    end
    subgraph Framework
        A[Strategies]
        M[Grid metering]
        R[CSV report]
    end
    P --> A
    A -->|Final answers| S
    K --> S
    A -->|Model calls| M
    S -->|Scores| R
    M -->|Usage| R
```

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
