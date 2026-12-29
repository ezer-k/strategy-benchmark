"""Run tasks, score separately and build a traceable report."""
import csv
import hashlib
import inspect
import json
import os
import platform
import statistics
import subprocess
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid7

import grid_metering

from .contracts import Answer, Score, Task
from .metering import RunRuntime, describe_models, resources


def read_tasks(path):
    tasks = []
    ids = set()
    for entry in json.loads(path.read_text(encoding="utf-8")):
        task_id = entry["id"]
        if not isinstance(task_id, str) or not task_id or task_id in ids:
            raise ValueError(f"Invalid or duplicate task ID: {task_id!r}")
        ids.add(task_id)
        prompt = entry["prompt"] if "prompt" in entry else (
            path.parent / entry["prompt_file"]).read_text(encoding="utf-8")
        expected = entry["expected"] if "expected" in entry else json.loads(
            (path.parent / entry["expected_file"]).read_text(encoding="utf-8"))
        format = entry.get("format", "text")
        if format not in {"text", "json"} or not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"{task_id}: invalid format or prompt")
        tasks.append((Task(task_id, prompt, format, entry.get("metadata", {})), expected))
    if not tasks:
        raise ValueError("Task suite is empty")
    return tasks


def git_commit(path):
    result = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                            capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def file_digest(fn):
    source = inspect.getsourcefile(fn)
    return hashlib.sha256(Path(source).read_bytes()).hexdigest() if source else None


def summarize(runs):
    result = []
    for name in dict.fromkeys(row["strategy"] for row in runs):
        rows = [r for r in runs if r["strategy"] == name]
        scores = [r["score"]["fraction"] for r in rows if r["score"] is not None]
        line = {"strategy": name, "runs": len(rows), "scored": len(scores),
                "strategy_errors": sum(r["error"] is not None for r in rows),
                "failed_attempts": sum(r["resources"]["failed_attempts"] for r in rows),
                "invalid_answers": sum(r["answer"] is None for r in rows),
                "truncated_attempts": sum(a.get("finish_reason") == "length"
                                          for r in rows for a in r["attempts"]),
                "runs_without_complete_token_metrics": sum(
                    r["resources"]["inference_without_token_usage"] > 0 for r in rows),
                "mean_score": statistics.mean(scores) if scores else None,
                "score_stdev": statistics.pstdev(scores) if scores else None,
                "mean_wall_seconds": statistics.mean(r["wall_seconds"] for r in rows)}
        for metric in ("tokens", "cpu_seconds", "startup_seconds", "energy_wh_modeled"):
            values = [r["resources"][metric] for r in rows]
            # Leave the mean unknown if any run has missing measurements.
            if metric == "tokens" and line["runs_without_complete_token_metrics"]:
                line["mean_tokens"] = None
            else:
                line[f"mean_{metric}"] = (
                    statistics.mean(values) if all(v is not None for v in values) else None)
        result.append(line)
    return result


def execute(db, store, customer, tasks, strategies, scorer_name, scorer,
            repetitions, context_size, threads, schema, out, model_names):
    models = describe_models(model_names)
    experiment = str(uuid7())
    out = out / experiment
    out.mkdir(parents=True, exist_ok=False)
    plan = {
        "experiment": experiment, "created_utc": datetime.now(timezone.utc).isoformat(),
        "schema": schema, "context_size": context_size, "threads": threads,
        "repetitions": repetitions, "platform": platform.platform(),
        "benchmark_commit": git_commit(Path(__file__).resolve().parent),
        "metering_commit": git_commit(Path(grid_metering.__file__).resolve().parent)
                           or os.getenv("GRID_METERING_REVISION"),
        "tasks_sha256": fingerprint([(asdict(t), expected) for t, expected in tasks]),
        "models": models, "scorer": scorer_name, "scorer_sha256": file_digest(scorer),
        "strategies": [{"name": name, "implementation": implementation,
                        "implementation_sha256": file_digest(fn), "options": options}
                       for name, implementation, fn, options in strategies],
    }
    (out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    runs = []
    with (out / "runs.jsonl").open("w", encoding="utf-8") as log:
        for task, expected in tasks:
            for name, implementation, strategy, options in strategies:
                for repetition in range(repetitions):
                    run_id = str(uuid7())
                    runtime = RunRuntime(store, run_id, customer, context_size, threads)
                    knobs = dict(options)
                    if implementation == "vote":
                        knobs.setdefault("seed", 42)
                    if knobs.get("seed") is not None:
                        knobs["seed"] += repetition * 1000
                    answer, error = Answer(None), None
                    start = time.perf_counter()
                    try:
                        answer = strategy(task, runtime, knobs)
                        if not isinstance(answer, Answer):
                            raise TypeError("Strategy must return Answer")
                    except Exception as exc:
                        answer, error = Answer(None), f"{type(exc).__name__}: {exc}"
                    elapsed = time.perf_counter() - start
                    event_ids = runtime.tracked.event_ids
                    usage = resources(db, event_ids)
                    score, score_error = None, None
                    no_answer_after_failure = answer.value is None and (
                        usage["failed_attempts"] or usage["starts_without_terminal"])
                    if error or no_answer_after_failure:
                        score_error = "Unscored after an execution failure"
                    else:
                        try:
                            result = scorer(task, expected, answer.value)
                            if not isinstance(result, Score):
                                raise TypeError("Scorer must return Score")
                            score = asdict(result) | {"fraction": result.fraction}
                        except Exception as exc:
                            score_error = f"{type(exc).__name__}: {exc}"
                    row = {"run_id": run_id, "task": task.id, "strategy": name,
                           "repetition": repetition + 1, "settings": knobs,
                           "wall_seconds": round(elapsed, 6), "answer": answer.value,
                           "diagnostics": answer.diagnostics, "error": error,
                           "score": score, "score_error": score_error, "event_ids": event_ids,
                           "attempts": runtime.attempts, "resources": usage}
                    log.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
                    log.flush()
                    runs.append(row)
                    label = f"{score['correct']}/{score['total']}" if score else "unscored"
                    print(f"{task.id}  {name}  #{repetition+1}  {label}  {elapsed:.2f}s", flush=True)

    summary = summarize(runs)
    with (out / "summary.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    fields = ("task", "strategy", "repetition", "run_id", "correct", "total", "fraction",
              "wall_seconds", *runs[0]["resources"].keys(), "error", "score_error")
    with (out / "runs.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(row | row["resources"] | (row["score"] or {}) for row in runs)
    (out / "summary.json").write_text(
        json.dumps({"plan": plan, "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# Strategy benchmark", "", f"Experiment `{experiment}`", "",
             "Energy is modeled. Request wall time includes orchestration and local model startup.",
             "Mean score weights each task run equally. Unknown token usage is shown as —.",
             "Failed calls and answers that could not be parsed remain in the report.", "",
             "| Strategy | Scored/runs | Mean score | Score SD | Mean wall s | Mean tokens | Mean CPU s | Mean modeled Wh | Failed calls | Invalid answers | Truncated calls |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for row in summary:
        def show(key, fmt):
            return "—" if row[key] is None else format(row[key], fmt)
        label = row["strategy"].replace("|", "\\|").replace("\n", " ")
        lines.append("| " + " | ".join([
            label, f"{row['scored']}/{row['runs']}", show("mean_score", ".1%"),
            show("score_stdev", ".1%"), show("mean_wall_seconds", ".2f"),
            show("mean_tokens", ".0f"), show("mean_cpu_seconds", ".2f"),
            show("mean_energy_wh_modeled", ".4f"), str(row["failed_attempts"]),
            str(row["invalid_answers"]), str(row["truncated_attempts"])]) + " |")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out, runs
