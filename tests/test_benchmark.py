import csv
import io
import json
import unittest
from contextlib import nullcontext, redirect_stdout
from unittest.mock import Mock, patch

from experiments.invoice import invoice
from strategy_benchmark.metering import Inference
from strategy_benchmark.strategies import layered_moa


class BenchmarkTests(unittest.TestCase):
    def test_invoice(self):
        expected = json.loads((invoice.HERE / "expected.json").read_text())
        self.assertEqual(invoice.score(json.dumps(expected), expected), 28)
        missing = expected.copy()
        del missing["total"]
        self.assertEqual(invoice.score(json.dumps(missing), expected), 27)
        self.assertEqual(invoice.score("not JSON", expected), 0)

    def test_partial_and_typed_fields(self):
        expected = {"supplier_id": "001", "total": 239, "items": [{"quantity": 1}]}
        partial = '{"supplier_id":1,"total":"239.00","items":[{"quantity":1}, {"quantity":'
        self.assertEqual(invoice.score(partial, expected), 2)
        self.assertEqual(invoice.score('{"total":239,"total":0}', expected), 0)
        self.assertEqual(invoice.score('{"items":[{"quantity":true}]}', expected), 0)

    def test_pdf_prompt(self):
        text = invoice.prompt()
        self.assertIn("נועה לוי", text)
        self.assertIn("DLSC015", text)
        self.assertIn("שקל חדש", text)
        self.assertNotIn("2026-12-20", text)

    def test_each_round_sees_only_previous_drafts(self):
        calls = {}

        def infer(model, prompt, *, system_prompt=None, seed=42, **kwargs):
            calls[seed] = (prompt, system_prompt)
            return f"response-{seed}"

        self.assertEqual(layered_moa(["a", "b"], "b")("question", infer), "response-42")
        self.assertEqual(calls[43], ("question", None))
        self.assertEqual(calls[44], calls[43])
        self.assertEqual(calls[45], calls[46])
        for seed, previous in [(45, (43, 44)), (42, (45, 46))]:
            prompt, references = calls[seed]
            self.assertEqual(prompt, "question")
            for draft in previous:
                self.assertIn(f"response-{draft}", references)
        self.assertNotIn("response-43", calls[42][1])

    def test_report_with_fake_grid(self):
        executor = Mock()
        executor.query.side_effect = [
            dict(id=str(i), type="inference.completed", metrics=dict(total_tokens=10, cpu_seconds=2),
                 data=dict(answer='{"total":239}', finish_reason="stop")) for i in range(17)]
        output = io.StringIO()
        with patch("strategy_benchmark.runner.ledger", return_value=nullcontext((executor, "demo"))):
            with redirect_stdout(output):
                invoice.run("question", {"total": 239}, invoice.STRATEGIES, invoice.score,
                            json_output=True)
        rows = list(csv.DictReader(io.StringIO(output.getvalue())))
        self.assertEqual([r["calls"] for r in rows], ["1", "1", "1", "7", "7"])
        self.assertEqual([r["score"] for r in rows], ["1"] * 5)
        self.assertEqual((rows[3]["tokens"], rows[3]["cpu_seconds"]), ("70", "14"))
        self.assertEqual(len({i for r in rows for i in r["event_ids"].split()}), 17)
        for call in executor.query.call_args_list:
            self.assertTrue(call.kwargs["json_output"])
            self.assertEqual(call.kwargs["timeout_seconds"], 1800)
            self.assertEqual(call.kwargs["max_tokens"], 768)
            self.assertEqual(call.args[1], "question")

    def test_execution_failure_is_not_a_wrong_answer(self):
        executor = Mock()
        executor.query.return_value = dict(id="x", type="inference.failed", data=dict(error="offline"))
        with self.assertRaisesRegex(RuntimeError, "offline"):
            Inference(executor, "demo")("model", "question")
