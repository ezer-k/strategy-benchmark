# Layered MoA on invoice extraction

The [Together paper](https://arxiv.org/html/2406.04692) and [reference implementation](https://github.com/togethercomputer/MoA/blob/1b5cab0f0905d9da821e37322ac6df96ba65e1a7/advanced-moa.py) pass all drafts from the previous layer to each new proposer as numbered references in the system message, while keeping the original user message. One final model synthesizes the answer. The paper's full run used six proposers per layer. This local experiment uses three.

All arms use the same five synthetic invoices, the same version of the deterministic invoice scorer, and Qwen2.5 3B with the same decoding settings for the scored answer. Mixed-MoA uses Qwen2.5 0.5B, SmolLM2 1.7B and Qwen2.5 3B in each proposal layer. Self-MoA uses three samples of Qwen2.5 3B. The two proposal layers run three calls concurrently with temperature 0.7 and distinct seeds. The final call uses temperature 0. The cap is 768 output tokens per call. All model calls use local quantized models on CPU, with up to 8,192 context tokens and two threads per process. Latency includes model server startup and shutdown.

## Results

One run per arm on the five invoices produced 75 model calls and 150 PostgreSQL events. All calls completed without truncation. Mean score gives each invoice equal weight. Tokens include all model inputs and outputs.

| Strategy | Mean score | Mean wall time | Mean tokens | Mean CPU time |
| --- | ---: | ---: | ---: | ---: |
| Qwen 3B alone | 76.7% | 9.31 s | 406 | 17.10 s |
| Mixed-MoA | 80.0% | 48.07 s | 5,094 | 142.48 s |
| Self-MoA | 76.7% | 51.30 s | 4,999 | 216.94 s |

The entire score difference came from `invoice-02`. Mixed-MoA recovered all six fields. Its best first-layer draft had five and majority voting on those drafts kept two. Across the five invoices, offline voting on the mixed first layer scored 49.4%, and voting on the self first layer scored 76.7%. The layered runs have four further model calls after those initial drafts.

On the 37-field Hebrew invoice, every final answer scored 0 because it contained an unescaped quotation mark in `בע"מ`. The mixed first-layer drafts collectively contained correct values for 23 fields, with 19 in the best single parseable draft and 5 in the strict majority vote. As a post-run diagnostic, escaping just that one quote in each stored final answer and rescoring yielded 36/37 for the single model and 32/37 for each layered arm. The official scores use the original answers.

## How this relates to the papers

Together's AlpacaEval 2.0 result is a length-controlled preference score against a fixed reference. [Later controlled experiments](https://aclanthology.org/2025.emnlp-main.1233/) found residual sensitivity to response length, and [other work](https://proceedings.mlr.press/v267/goel25b.html) found that model judges favor answers from models with similar errors. The invoice scorer compares parsed fields to known values.

[Balancing Act (ICLR 2025)](https://proceedings.iclr.cc/paper_files/paper/2025/hash/a5554e55d7a21e62d0d7a028ec0ea1c7-Abstract-Conference.html) studies when complementary model skills improve an ensemble. [Rethinking Mixture-of-Agents (2025)](https://arxiv.org/html/2502.00674) finds that sampling the strongest model repeatedly often outperforms mixing models of different quality. Mixing models in this pilot also changes model capacity, and the two Qwen checkpoints share a family.

## Reproduce

Run the [layered plan](../README.md#run-layered-moa), then audit the recorded first-layer drafts:

```sh
python examples/audit_moa_drafts.py out/<experiment-id> --tasks examples/invoices.json
```

The draft audit checks which expected fields appeared correctly in at least one first-layer draft. This coverage uses known answers after the run. It also scores a strict field-by-field majority vote on those same drafts. Both diagnostics leave the final experiment scores intact.
