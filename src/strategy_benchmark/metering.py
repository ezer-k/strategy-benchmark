"""Grid records every call in PostgreSQL and returns its terminal event."""
import os
from contextlib import contextmanager

from grid_metering.cli import ensure_customer
from grid_metering.db import connect
from grid_metering.events import EventStore
from grid_metering.executors import ModelExecutor


@contextmanager
def ledger():
    db = connect()
    try:
        db.execute("CREATE SCHEMA IF NOT EXISTS benchmark")
        db.execute("SET search_path TO benchmark, pg_catalog")
        db.init_schema()
        store = EventStore(db, os.getenv("SITE_ID", "benchmark-site"),
                           os.getenv("NODE_ID", "benchmark-node"))
        yield ModelExecutor(store, threads=2), ensure_customer(db, "Strategy benchmark")
    finally:
        db.close()


class Inference:
    def __init__(self, executor, customer, json_output=False):
        self.executor = executor
        self.customer = customer
        self.events = []
        self.json_output = json_output

    def __call__(self, model, prompt, *, system_prompt=None, temperature=0, seed=42):
        event = self.executor.query(
            self.customer, prompt, model=model, system_prompt=system_prompt,
            temperature=temperature, seed=seed, max_tokens=768, context_size=8192,
            json_output=self.json_output, timeout_seconds=1800)
        self.events.append(event)
        if event["type"] != "inference.completed":
            raise RuntimeError(f"{model} ({event['id']}): {event['data'].get('error')}")
        return event["data"]["answer"]
