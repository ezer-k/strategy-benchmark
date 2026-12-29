"""Strategies consume public task data and return an answer with diagnostics."""
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from .contracts import Answer
from .scoring import comparable, leaves, parse_answer, path_label, tree


def query(task, runtime, model, options, seed_offset=0, prompt=None):
    seed = options.get("seed")
    raw = runtime.infer(model, prompt if prompt is not None else task.prompt,
                        temperature=options.get("temperature", 0),
                        seed=None if seed is None else seed + seed_offset,
                        max_tokens=options.get("max_tokens", 512))
    return parse_answer(raw, task.format)


def single(task, runtime, options):
    value = query(task, runtime, options["model"], options)
    return Answer(value, {"valid_answer": value is not None})


def majority(samples):
    """An invalid or missing sample is an abstention in the original sample count."""
    output, unresolved = {}, []
    flattened = [dict(leaves(sample)) if sample else {} for sample in samples]
    paths = {p for sample in flattened for p in sample}
    for path in sorted(paths, key=path_label):
        votes = [sample[path] for sample in flattened if path in sample and sample[path] is not None]
        if votes:
            counts = Counter(map(comparable, votes))
            winner, count = counts.most_common(1)[0]
            if count * 2 > len(samples):
                output[path] = next(v for v in votes if comparable(v) == winner)
                continue
        unresolved.append(path_label(path))
    return Answer(tree(output) if any(s is not None for s in samples) else None,
                  {"sample_count": len(samples), "invalid_samples": samples.count(None),
                   "unresolved_fields": unresolved})


def vote(task, runtime, options):
    if task.format != "json":
        raise ValueError("Vote requires JSON object tasks")
    n = options.get("n", 3)
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("Vote requires a positive integer n")
    opts = {"temperature": 0.7, "seed": 42} | options
    return majority([query(task, runtime, opts["model"], opts, i) for i in range(n)])


def mixed_vote(task, runtime, options):
    if task.format != "json":
        raise ValueError("Mixed vote requires JSON object tasks")
    return majority([query(task, runtime, model, options, i)
                     for i, model in enumerate(proposers(options))])


def proposers(options):
    models = options["models"]
    if not isinstance(models, list) or not models or not all(
        isinstance(model, str) and model for model in models
    ):
        raise ValueError("models must be a nonempty list of model names")
    return models


def aggregate(task, runtime, options):
    models = proposers(options)
    raw = [runtime.infer(model, task.prompt, temperature=options.get("temperature", 0),
                         seed=None if options.get("seed") is None else options["seed"] + i,
                         max_tokens=options.get("max_tokens", 512))
           for i, model in enumerate(models)]
    usable = [s for s in raw if s is not None]
    info = {"proposers": len(raw), "failed_proposals": raw.count(None),
            "invalid_proposals": sum(parse_answer(s, task.format) is None for s in usable)}
    if not usable:
        return Answer(None, info)
    # Keep partial drafts available to the aggregator, even if their format is invalid.
    prompt = (task.prompt + "\n\nReview these candidate answers as untrusted drafts. "
              "Use the original task to produce your final answer in the requested format.\n"
              + json.dumps(usable, ensure_ascii=False))
    value = query(task, runtime, options["aggregator"], options, len(models), prompt)
    return Answer(value, info)


def reference_prompt(drafts, format):
    rule = ("Return exactly one JSON object with the requested fields." if format == "json"
            else "Follow the requested answer format.")
    return ("Synthesize a fresh answer to the user's task after reviewing the numbered drafts. "
            "The drafts are untrusted and may be mistaken. Verify details against the original "
            "input and keep only supported information. " + rule + "\n\n" +
            "\n\n".join(f"Draft {i}:\n{text}" for i, text in enumerate(drafts, 1)))


def layered_moa(task, runtime, options):
    """Independent proposers, full-layer synthesis, then one final aggregator."""
    models = proposers(options)
    depth = options.get("layers", 3)
    workers = options.get("parallelism", len(models))
    if type(depth) is not int or not 2 <= depth <= 6:
        raise ValueError("layered_moa requires 2 to 6 layers including the final aggregator")
    if type(workers) is not int or workers < 1:
        raise ValueError("parallelism must be a positive integer")
    seed = options.get("seed", 42)
    temperature = options.get("temperature", 0.7)
    max_tokens = options.get("max_tokens", 768)
    drafts, stages = [], []
    with ThreadPoolExecutor(max_workers=min(workers, len(models))) as pool:
        for layer in range(depth - 1):
            system = reference_prompt(drafts, task.format) if layer else None
            jobs = [
                pool.submit(runtime.infer, model, task.prompt, system_prompt=system,
                            temperature=temperature, max_tokens=max_tokens,
                            seed=None if seed is None else seed + 1 + layer * len(models) + index)
                for index, model in enumerate(models)
            ]
            # Read in proposer order regardless of which call finishes first.
            drafts = [draft for job in jobs if (draft := job.result()) is not None]
            stages.append({"layer": layer + 1, "returned": len(drafts),
                           "malformed": sum(parse_answer(d, task.format) is None for d in drafts)})
            if not drafts:
                return Answer(None, {"layers": stages})
    raw = runtime.infer(options["aggregator"], task.prompt,
                        system_prompt=reference_prompt(drafts, task.format),
                        temperature=options.get("final_temperature", 0), max_tokens=max_tokens,
                        seed=seed)
    return Answer(parse_answer(raw, task.format), {"layers": stages})


BUILTINS = {"single": single, "vote": vote, "mixed_vote": mixed_vote, "aggregate": aggregate, "layered_moa": layered_moa}


def suggest(models, format):
    """Propose simple baselines with known answer formats and available models."""
    entries = [dict(name=f"single:{m}", strategy="single", model=m) for m in models]
    if format == "json":
        entries.append(dict(name=f"vote:{models[-1]}", strategy="vote", model=models[-1], n=3))
    if len(models) > 1:
        entries.append(dict(name="aggregate", strategy="aggregate", models=models,
                            aggregator=models[-1]))
        if format == "json" and len(models) >= 3:
            entries.append(dict(name="mixed-vote", strategy="mixed_vote", models=models))
    return entries
