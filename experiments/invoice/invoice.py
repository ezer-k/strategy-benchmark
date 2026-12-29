"""One invoice, five strategies, one point per correct field."""
import json
import re
import subprocess
from pathlib import Path

import jiter

from strategy_benchmark.runner import run
from strategy_benchmark.strategies import layered_moa, single

HERE = Path(__file__).parent
MODELS = ["qwen-0.5b", "smollm2-1.7b", "qwen-3b"]
FINAL = MODELS[-1]
STRATEGIES = {
    **{model: single(model) for model in MODELS},
    "Mixed-MoA": layered_moa(MODELS, FINAL),
    "Self-MoA": layered_moa([FINAL] * 3, FINAL),
}


def prompt():
    raw = subprocess.check_output(["pdftotext", "-layout", HERE / "invoice.pdf", "-"]).decode()
    text = re.sub(r"[ \t]+", " ", re.sub(r"[\u202a-\u202e]", "", raw)).strip()
    return (HERE / "prompt.txt").read_text() + "\nInvoice:\n---\n" + text + "\n---"


def matches(got, want):
    """Count expected fields in document order. Extra items earn no points."""
    if isinstance(want, dict):
        return sum(matches(got.get(k), v) for k, v in want.items()) if isinstance(got, dict) else 0
    if isinstance(want, list):
        return sum(matches(g, w) for g, w in zip(got, want)) if isinstance(got, list) else 0
    if isinstance(want, str):
        return isinstance(got, str) and normalize(got) == normalize(want)
    try:
        return float(str(got).replace(",", "")) == want
    except ValueError:
        return False


def normalize(value):
    return " ".join(value.split()).replace("׳", "'").replace("״", '"').replace("־", "-")


def score(answer, expected):
    """Keep completed fields when generation stops in the middle of an item."""
    try:
        data = jiter.from_json(answer.encode(), partial_mode=True, catch_duplicate_keys=True)
    except ValueError:
        return 0
    return matches(data, expected)


if __name__ == "__main__":
    run(prompt(), json.loads((HERE / "expected.json").read_text()), STRATEGIES, score,
        json_output=True)
