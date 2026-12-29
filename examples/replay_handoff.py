"""Reproduce the historical extraction scores without GPU work or ledger writes."""
import json
import re
import sys
from collections import Counter
from pathlib import Path

from strategy_benchmark.scoring import leaves, reject_constant


def read_sample(path):
    # Historical files are llama-cli transcripts with JSON surrounded by logs.
    m = re.search(r"\{.*\}", path.read_text(encoding="utf-8"), re.S)
    if not m:
        return None
    try:
        value = json.loads(m.group(), parse_constant=reject_constant)
    except ValueError:
        return None
    return dict(leaves(value)) if isinstance(value, dict) else None


def normalize(value):
    # Historical v0 rules retained solely to reproduce the handoff's numbers.
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().strip('"').replace(",", "").replace("₪", "").replace('ש"ח', "").strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if m:
        return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    return float(text) if re.fullmatch(r"-?\d+(\.\d+)?", text) else " ".join(text.split())


def replay(root):
    truth = dict(leaves(json.loads((root / "ground-truth-01.json").read_text(encoding="utf-8"))))
    first = root / "outputs" / "output-qwen05b-01.txt"
    files = [first, *sorted(first.parent.glob("output-qwen05b-01-sample*.txt"))]
    samples = [read_sample(p) for p in files]
    single = sum(path in samples[0] and normalize(samples[0][path]) == normalize(want)
                 for path, want in truth.items())
    voted = 0
    for path, want in truth.items():
        votes = [normalize(s[path]) for s in samples if s and path in s and s[path] not in (None, "")]
        # Historical plurality used first occurrence for ties. The live strategy abstains.
        if votes:
            voted += Counter(votes).most_common(1)[0][0] == normalize(want)
    return single, voted, len(truth), len(files), samples.count(None)


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "handoff"
    single, vote, fields, samples, invalid = replay(root)
    print(f"Historical single {single}/{fields}, plurality {vote}/{fields}, invalid {invalid}/{samples}")
    raise SystemExit((single, vote, fields, samples, invalid) != (20, 22, 37, 15, 1))
