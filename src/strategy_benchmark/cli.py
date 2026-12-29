"""CLI for proposing strategies and running scored, metered experiments."""
import argparse
import importlib
import json
import re
from pathlib import Path

from .metering import open_ledger
from .runner import execute, read_tasks
from .scoring import BUILTINS as SCORERS
from .strategies import BUILTINS as STRATEGIES, suggest


def resolve(spec, builtins):
    if spec in builtins:
        return builtins[spec]
    module, sep, name = spec.partition(":")
    if not sep:
        raise ValueError(f"Unknown plugin {spec!r}. Use a built-in or module:callable")
    fn = getattr(importlib.import_module(module), name)
    if not callable(fn):
        raise ValueError(f"Plugin is not callable: {spec}")
    return fn


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def main(argv=None):
    cli = argparse.ArgumentParser(prog="strategy-benchmark")
    sub = cli.add_subparsers(dest="command", required=True)
    for command in ("suggest", "run"):
        p = sub.add_parser(command)
        p.add_argument("--tasks", type=Path, required=True)
        p.add_argument("--models", nargs="+", help="Model names for suggestions or custom strategies")
    run = p
    run.add_argument("--strategies", type=Path, help="JSON strategy configurations")
    run.add_argument("--scorer", required=True, help="exact, fields, invoice-fields-v1, or module:callable")
    run.add_argument("--repetitions", type=positive, default=1)
    run.add_argument("--threads", type=positive, default=3)
    run.add_argument("--context-size", type=positive, default=4096)
    run.add_argument("--schema", default="benchmark")
    run.add_argument("--customer", default="Strategy benchmark")
    run.add_argument("--out", type=Path, default=Path("out"))
    args = cli.parse_args(argv)
    try:
        tasks = read_tasks(args.tasks)
        formats = {task.format for task, _ in tasks}
        if args.command == "suggest" or args.strategies is None:
            requested = list(dict.fromkeys(args.models or ["qwen-0.5b"]))
            options = suggest(requested, "json" if formats == {"json"} else "text")
        else:
            options = json.loads(args.strategies.read_text(encoding="utf-8"))
        if args.command == "suggest":
            print(json.dumps(options, indent=2))
            return 0
        if not re.fullmatch(r"benchmark(?:_[a-z0-9_]+)?", args.schema) or len(args.schema) > 63:
            raise ValueError("Use benchmark or benchmark_<name> for the isolated schema")
        scorer = resolve(args.scorer, SCORERS)
        strategies = []
        model_names = set(args.models or [])
        labels = set()
        for spec in options:
            name, implementation = spec["name"], spec["strategy"]
            if name in labels:
                raise ValueError(f"Duplicate strategy name: {name}")
            labels.add(name)
            knobs = {k: v for k, v in spec.items() if k not in ("name", "strategy")}
            if "models" in knobs:
                model_names.update(knobs["models"])
            model_names.update(knobs[k] for k in ("model", "aggregator") if k in knobs)
            strategies.append((name, implementation, resolve(implementation, STRATEGIES), knobs))
        if not strategies:
            raise ValueError("Choose at least one strategy")
        db, store, customer = open_ledger(args.schema, args.customer)
        try:
            out, rows = execute(db, store, customer, tasks, strategies, args.scorer, scorer,
                                args.repetitions, args.context_size, args.threads, args.schema,
                                args.out, model_names)
        finally:
            db.close()
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        cli.error(str(exc))
    print(out.resolve())
    return int(any(r["error"] or r["score_error"] or r["resources"]["failed_attempts"]
                   or r["resources"]["starts_without_terminal"] for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
