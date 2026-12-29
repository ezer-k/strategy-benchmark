"""Read a layered experiment's metered first-round drafts and score them offline."""
import argparse
import json
import statistics
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from psycopg import sql

from grid_metering.db import connect

from strategy_benchmark.cli import resolve
from strategy_benchmark.runner import file_digest, fingerprint, read_tasks
from strategy_benchmark.scoring import BUILTINS, parse_answer
from strategy_benchmark.strategies import majority


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report_dir", type=Path)
    parser.add_argument("--tasks", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((args.report_dir / "plan.json").read_text())
    rows = [json.loads(line) for line in (args.report_dir / "runs.jsonl").read_text().splitlines()]
    cases = read_tasks(args.tasks)
    if fingerprint([(asdict(task), expected) for task, expected in cases]) != plan["tasks_sha256"]:
        parser.error("Task suite differs from the experiment plan")
    tasks = {task.id: (task, expected) for task, expected in cases}
    scorer = resolve(plan["scorer"], BUILTINS)
    if file_digest(scorer) != plan["scorer_sha256"]:
        parser.error("Scorer differs from the experiment plan")
    strategies = {entry["name"] for entry in plan["strategies"]
                  if entry["implementation"] == "layered_moa"}
    runs = [row for row in rows if row["strategy"] in strategies]
    ids = [attempt["event_id"] for row in runs for attempt in row["attempts"]]
    db = connect()
    try:
        db.execute(sql.SQL("SET search_path TO {}, pg_catalog").format(sql.Identifier(plan["schema"])))
        events = {row["id"]: row for row in db.query(
            "SELECT id,type,data FROM events WHERE id=ANY(%s::text[])", (ids,))}
    finally:
        db.close()
    if len(events) != len(set(ids)):
        raise RuntimeError("The ledger is missing some of the reported events")

    summary = defaultdict(list)
    for row in runs:
        task, expected = tasks[row["task"]]
        drafts = [events[a["event_id"]] for a in row["attempts"]
                  if not events[a["event_id"]]["data"]["has_system_prompt"]]
        if not drafts:
            continue
        values = [parse_answer(event["data"].get("answer"), task.format) for event in drafts]
        scores = [scorer(task, expected, value).details for value in values]
        if "correct" not in scores[0] or "expected_fields" not in scores[0]:
            parser.error("Draft audit requires a field scorer")
        correct_sets = [set(score["correct"]) for score in scores]
        total = scores[0]["expected_fields"]
        any_correct = len(set.union(*correct_sets)) / total
        best_draft = max(map(len, correct_sets)) / total
        requested = len(row["settings"]["models"])
        voted = majority(values + [None] * (requested - len(values)))
        vote_score = scorer(task, expected, voted.value).fraction
        summary[row["strategy"]].append((best_draft, any_correct, vote_score))
        print(f"{row['task']}\t{row['strategy']}\tbest draft {best_draft:.1%}\t"
              f"any draft correct {any_correct:.1%}\tvote score {vote_score:.1%}")
    for name, observations in summary.items():
        best, oracle, vote_score = map(statistics.mean, zip(*observations))
        print(f"{name}\tmean best draft {best:.1%}\tmean any draft correct {oracle:.1%}\t"
              f"complementary fields {(oracle-best)*100:.1f} pp\tmean vote score {vote_score:.1%}")


if __name__ == "__main__":
    main()
