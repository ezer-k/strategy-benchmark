"""Compare strategies on one prompt. Only the scorer sees the answer key."""
import csv
import sys
from time import perf_counter

from .metering import Inference, ledger


def run(prompt, expected, strategies, score, *, json_output=False):
    report = csv.writer(sys.stdout)
    report.writerow(["strategy", "answer", "score", "finish", "calls", "seconds", "tokens",
                     "cpu_seconds", "event_ids"])
    with ledger() as (executor, customer):
        for name, strategy in strategies.items():
            infer = Inference(executor, customer, json_output)
            start = perf_counter()
            answer = strategy(prompt, infer)
            elapsed = perf_counter() - start
            events = infer.events
            report.writerow([
                name, answer, score(answer, expected), events[-1]["data"]["finish_reason"],
                len(events), round(elapsed, 2),
                sum(e["metrics"]["total_tokens"] for e in events),
                round(sum(e["metrics"]["cpu_seconds"] for e in events), 2),
                " ".join(e["id"] for e in events),
            ])
