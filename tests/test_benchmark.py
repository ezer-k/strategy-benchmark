import unittest
from pathlib import Path

from strategy_benchmark.contracts import Task
from strategy_benchmark.runner import read_tasks, summarize
from strategy_benchmark.scoring import invoice, nested_fields, parse_answer
from strategy_benchmark.strategies import aggregate, majority, suggest, vote


class FakeRuntime:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def infer(self, model, prompt, **options):
        self.calls.append((model, prompt, options))
        return next(self.responses)


class StrategyTests(unittest.TestCase):
    task = Task("demo", "Extract JSON.", "json")

    def test_invalid_and_duplicate_json(self):
        for value in ['{"a":NaN}', '{"a":1e999}', '{"a":1,"a":2}', "[1]", "oops"]:
            self.assertIsNone(parse_answer(value, "json"))
        self.assertEqual(parse_answer('```json\n{"a":1}\n```', "json"), {"a": 1})

    def test_majority_is_over_requested_samples_at_leaf_level(self):
        a = {"items": [{"sku": "a", "quantity": 1}, {"sku": "b", "quantity": 3}]}
        b = {"items": [{"sku": "a", "quantity": 2}, {"sku": "b", "quantity": 3}]}
        result = majority([a, b, None])
        self.assertEqual(result.value, {"items": [{"sku": "a"}, {"sku": "b", "quantity": 3}]})
        self.assertEqual(result.diagnostics["invalid_samples"], 1)
        self.assertEqual(majority([a, None]).value, {})

    def test_aggregate_keeps_partial_candidates_and_metered_calls(self):
        rt = FakeRuntime(['{"a":1}', 'a is likely 2', '{"a":1}'])
        result = aggregate(self.task, rt, {"models": ["a", "b"], "aggregator": "c"})
        self.assertEqual(result.value, {"a": 1})
        self.assertEqual(result.diagnostics["invalid_proposals"], 1)
        self.assertEqual([call[0] for call in rt.calls], ["a", "b", "c"])
        self.assertIn("a is likely 2", rt.calls[-1][1])

    def test_vote_varies_seeds(self):
        rt = FakeRuntime(['{"a":1}', '{"a":1}', '{"a":2}'])
        self.assertEqual(vote(self.task, rt, {"model": "a", "seed": 7}).value, {"a": 1})
        self.assertEqual([call[2]["seed"] for call in rt.calls], [7, 8, 9])

    def test_scoring_counts_extra_leaves_and_keeps_identifier_types(self):
        expected = {"id": "007", "total_ils": 1020, "items": [{"n": 1}], "issue_date": "2026-12-14"}
        actual = {"id": 7, "total_ils": "₪1,020", "items": [{"n": 1}, {"n": 2}],
                  "issue_date": "14/12/2026"}
        self.assertEqual((invoice(self.task, expected, actual).correct,
                          invoice(self.task, expected, actual).total), (3, 5))
        self.assertEqual(nested_fields(self.task, expected, None).correct, 0)

    def test_suggest_depends_on_format_and_keeps_aggregator_baseline(self):
        names = ["small", "medium", "strong"]
        plan = suggest(names, "json")
        self.assertIn("single:strong", [row["name"] for row in plan])
        self.assertIn("mixed_vote", [row["strategy"] for row in plan])
        self.assertNotIn("vote", [row["strategy"] for row in suggest(names, "text")])

    def test_handoff_task_has_37_scored_fields(self):
        root = Path(__file__).resolve().parents[1]
        task, expected = read_tasks(root / "examples" / "invoices.json")[0]
        self.assertEqual(invoice(task, expected, expected).total, 37)
        self.assertFalse(hasattr(task, "expected"))

    def test_summary_marks_incomplete_tokens(self):
        resources = {"failed_attempts": 1, "inference_without_token_usage": 1,
                     "tokens": 30, "cpu_seconds": 1., "startup_seconds": .5, "energy_wh_modeled": .01}
        row = {"strategy": "s", "score": {"fraction": .5}, "error": None, "answer": None, "attempts": [],
               "resources": resources, "wall_seconds": 1.}
        self.assertIsNone(summarize([row])[0]["mean_tokens"])
        self.assertEqual(summarize([row])[0]["failed_attempts"], 1)
