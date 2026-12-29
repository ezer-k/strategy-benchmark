"""One point per correct call. Generated Python only runs in Docker."""
import json
import re
import subprocess
from pathlib import Path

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

# Today is fixed to April 22, 2024 inside the checker.
EXPECTED = {
    (None, False): [5784, "ניסן", 14],
    (None, True): [5784, "ניסן", 15],
    ("2024-02-10", False): [5784, "אדר א׳", 1],
    ("2024-03-11", False): [5784, "אדר ב׳", 1],
    ("2025-03-14", False): [5785, "אדר", 14],
    ("2024-03-10", True): [5784, "אדר ב׳", 1],
    ("2024-10-02", False): [5784, "אלול", 29],
    ("2024-10-02", True): [5785, "תשרי", 1],
}


def score(answer, expected):
    block = re.search(r"```(?:python|py)?\s*\n(.*?)```", answer, re.S | re.I)
    source = block[1] if block else answer
    process = subprocess.run(
        ["docker", "run", "--rm", "-i", "--network=none", "--read-only",
         "--cap-drop=ALL", "--security-opt=no-new-privileges", "--memory=128m",
         "--pids-limit=16", "--log-driver=none", "hebrew-date-check",
         "timeout", "-s", "KILL", "3", "python", "-I", "-c", (HERE / "check.py").read_text()],
        input=json.dumps([source, list(expected)]).encode(), stdout=subprocess.PIPE,
        timeout=30,
    )
    if process.returncode in (1, 124, 137):
        return 0
    process.check_returncode()
    try:
        results = json.loads(process.stdout)
    except (ValueError, UnicodeError):
        return 0
    if not isinstance(results, list) or len(results) != len(expected):
        return 0
    return sum(got == want for got, want in zip(results, expected.values()))


if __name__ == "__main__":
    run((HERE / "prompt.txt").read_text(), EXPECTED, STRATEGIES, score)
