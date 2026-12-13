"""Benchmark hors ligne du Code Execution MCP (issue #75, CE-07) : reproductible et honnete."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import benchmark_code_execution as bench  # noqa: E402


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = bench.run(repeat=2, extra=10)
        cls.rows = {(r["scenario"], r["mode"]): r for r in cls.report["rows"]}

    def test_every_mode_succeeds_with_deterministic_context_sizes(self):
        self.assertEqual(len(self.report["rows"]), 4 * len(bench.SCENARIOS))
        for row in self.report["rows"]:
            self.assertEqual(row["success_rate"], 1, row)
            self.assertTrue(row["deterministic"], row)
            self.assertEqual(row["tokens_estimated"], -(-row["context_bytes"] // bench.BYTES_PER_TOKEN))

    def test_same_bytes_across_runs_and_cache_states(self):
        again = {(r["scenario"], r["mode"]): r["context_bytes"] for r in bench.run(repeat=1, extra=10)["rows"]}
        self.assertEqual(again, {key: row["context_bytes"] for key, row in self.rows.items()})
        for scenario in bench.SCENARIOS:
            self.assertEqual(self.rows[(scenario["id"], "runner-froid")]["context_bytes"],
                             self.rows[(scenario["id"], "runner-chaud")]["context_bytes"])

    def test_runner_wins_on_large_or_chained_results_and_loses_on_a_single_short_call(self):
        for scenario in ("S1-gros-resultat", "S2-enchainement"):
            self.assertLess(self.rows[(scenario, "runner-chaud")]["context_bytes"] * 10,
                            self.rows[(scenario, "direct-differe")]["context_bytes"], scenario)
        short = "S3-appel-unique-court"
        self.assertGreater(self.rows[(short, "runner-chaud")]["context_bytes"],
                           self.rows[(short, "direct-differe")]["context_bytes"])

    def test_same_number_of_tool_calls(self):
        for scenario in bench.SCENARIOS:
            calls = {self.rows[(scenario["id"], mode)]["calls"]
                     for mode in ("direct", "direct-differe", "runner-froid", "runner-chaud")}
            self.assertEqual(len(calls), 1, scenario["id"])

    def test_markdown_table(self):
        table = bench.markdown(self.report)
        self.assertTrue(table.startswith("| Scenario | Mode | Octets de contexte"))
        self.assertEqual(len(table.splitlines()), 2 + len(self.report["rows"]))


if __name__ == "__main__":
    unittest.main()
