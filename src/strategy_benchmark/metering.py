"""Use the existing ledger and executors for every model and function attempt."""
import os
from threading import Lock

from psycopg import sql

from grid_metering.cli import ensure_customer
from grid_metering.db import connect
from grid_metering.events import EventStore
from grid_metering.executors import FunctionExecutor, ModelExecutor
from grid_metering.models import MODELS, model_path


class RunStore:
    def __init__(self, store, run_id):
        self.store = store
        self.run_id = run_id
        self.event_ids = []
        self.lock = Lock()

    def append(self, kind, **kwargs):
        kwargs["metadata"] = (kwargs.get("metadata") or {}) | {"benchmark_run_id": self.run_id}
        event = self.store.append(kind, **kwargs)
        with self.lock:
            self.event_ids.append(event["id"])
        return event


class RunRuntime:
    def __init__(self, store, run_id, customer, context_size, threads):
        self.tracked = RunStore(store, run_id)
        self.customer, self.context_size = customer, context_size
        self.model_executor = ModelExecutor(self.tracked, threads=threads)
        self.function_executor = FunctionExecutor(self.tracked)
        self.attempts = []

    def infer(self, model, prompt, *, temperature=0, seed=None, max_tokens=512,
              system_prompt=None):
        event = self.model_executor.query(
            self.customer, prompt, model=model, temperature=temperature, seed=seed,
            max_tokens=max_tokens, context_size=self.context_size, system_prompt=system_prompt)
        with self.tracked.lock:
            self.attempts.append({"event_id": event["id"], "type": event["type"], "model": model,
                              "seed": seed, "temperature": temperature,
                              "finish_reason": event["data"].get("finish_reason"),
                              "error": event["data"].get("error")})
        return event["data"]["answer"] if event["type"] == "inference.completed" else None

    def function(self, code, payload=None, *, timeout_seconds=30):
        # Only trusted checker/plugin code should call this method.
        import math
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be finite and positive")
        event = self.function_executor.run(self.customer, code, payload, timeout_seconds)
        self.attempts.append({"event_id": event["id"], "type": event["type"]})
        return event["data"]["output"] if event["type"] == "function.completed" else None


def open_ledger(schema, customer):
    db = connect()
    try:
        name = sql.Identifier(schema)
        db.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(name))
        db.execute(sql.SQL("SET search_path TO {}, pg_catalog").format(name))
        db.init_schema()
        store = EventStore(db, os.getenv("SITE_ID", "benchmark-site"),
                           os.getenv("NODE_ID", "benchmark-node"))
        return db, store, ensure_customer(db, customer)
    except BaseException:
        db.close()
        raise


def describe_models(names):
    selected = {}
    for name in sorted(set(names)):
        if name not in MODELS:
            raise ValueError(f"Unknown model: {name}")
        path = model_path(name)
        if not path.is_file():
            raise FileNotFoundError(f"Missing model {name}: {path}. Run the metering download script.")
        selected[name] = MODELS[name]
    return selected


def resources(db, event_ids):
    if len(event_ids) != len(set(event_ids)):
        raise RuntimeError("Duplicate event ID in a run")
    rows = db.query("""
        WITH terminal AS (
            SELECT metrics, type FROM events
            WHERE id = ANY(%s::text[])
              AND type IN ('inference.completed','inference.failed',
                           'function.completed','function.failed')
        )
        SELECT (SELECT count(*) FROM events WHERE id = ANY(%s::text[])) AS events,
               count(*) AS terminal_events,
               count(*) FILTER (WHERE type LIKE '%%.failed') AS failed_attempts,
               count(*) FILTER (WHERE type LIKE 'inference.%%' AND
                   metrics->>'total_tokens' IS NULL) AS inference_without_token_usage,
               sum((metrics->>'prompt_tokens')::bigint)::bigint AS input_tokens,
               sum((metrics->>'completion_tokens')::bigint)::bigint AS output_tokens,
               sum((metrics->>'total_tokens')::bigint)::bigint AS tokens,
               sum((metrics->>'cpu_seconds')::double precision) AS cpu_seconds,
               sum((metrics->>'wall_seconds')::double precision) AS work_wall_seconds,
               sum((metrics->>'startup_wall_seconds')::double precision) AS startup_seconds,
               sum((metrics->>'total_energy_wh')::double precision) AS energy_wh_modeled
        FROM terminal
    """, (event_ids, event_ids))
    row = rows[0]
    if row["events"] != len(event_ids):
        raise RuntimeError("Some ledger event IDs could not be read back")
    row["starts_without_terminal"] = row["events"] - 2 * row["terminal_events"]
    return row
