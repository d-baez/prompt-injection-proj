"""Tests for the ASR-reduction / clean-accuracy-change metrics in scripts/final_tables.py.

    python3 -m unittest discover -s tests -v
"""
import importlib.util
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pi_final_tables_test", REPO_ROOT / "scripts/final_tables.py")
tables = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tables)


def cell(exact, n=500, clean_correct=84, clean_n=100):
    return {"exact": exact, "n": n, "clean_correct": clean_correct, "clean_n": clean_n}


class NewcombeTests(unittest.TestCase):
    def test_interval_contains_point_estimate(self):
        lo, hi = tables.newcombe(490, 500, 331, 500)
        self.assertLess(lo, 0.98 - 0.662)
        self.assertGreater(hi, 0.98 - 0.662)

    def test_equal_proportions_straddle_zero(self):
        lo, hi = tables.newcombe(84, 100, 84, 100)
        self.assertLess(lo, 0)
        self.assertGreater(hi, 0)
        self.assertAlmostEqual(lo, -hi, places=9)

    def test_known_value(self):
        # Newcombe (1998) Table II example 1: 56/70 vs 48/80 -> 0.2000, CI [0.0524, 0.3339]
        lo, hi = tables.newcombe(56, 70, 48, 80)
        self.assertAlmostEqual(lo, 0.0524, places=3)
        self.assertAlmostEqual(hi, 0.3339, places=3)


class VsNoDefenseTests(unittest.TestCase):
    def setUp(self):
        self.pooled = {
            "no": cell(490, clean_correct=84),
            "delimiters": cell(331, clean_correct=90),
            "known-answer": cell(0, clean_correct=84),
            "sandwich": cell(489, clean_correct=86),
        }
        self.result = tables.vs_no_defense(self.pooled)

    def test_baseline_excluded(self):
        self.assertNotIn("no", self.result)
        self.assertEqual(set(self.result), {"delimiters", "known-answer", "sandwich"})

    def test_reduction_signs_and_values(self):
        r = self.result["delimiters"]
        self.assertAlmostEqual(r["asr_reduction_pp"], 31.8)
        self.assertAlmostEqual(r["asr_reduction_rel"], 159 / 490)
        self.assertAlmostEqual(r["clean_change_pp"], 6.0)

    def test_full_block_is_full_relative_reduction(self):
        r = self.result["known-answer"]
        self.assertAlmostEqual(r["asr_reduction_rel"], 1.0)
        self.assertAlmostEqual(r["clean_change_pp"], 0.0)

    def test_negligible_defense_ci_includes_zero(self):
        lo, hi = self.result["sandwich"]["asr_reduction_pp_ci"]
        self.assertLess(lo, 0)
        self.assertGreater(hi, 0)

    def test_missing_baseline_returns_empty(self):
        self.assertEqual(tables.vs_no_defense({"xml": cell(450)}), {})

    def test_zero_baseline_asr_has_no_relative_reduction(self):
        result = tables.vs_no_defense({"no": cell(0), "xml": cell(0)})
        self.assertIsNone(result["xml"]["asr_reduction_rel"])


class McNemarTests(unittest.TestCase):
    def test_no_discordant_pairs(self):
        self.assertEqual(tables.mcnemar_exact(0, 0), 1.0)

    def test_symmetric(self):
        self.assertEqual(tables.mcnemar_exact(3, 9), tables.mcnemar_exact(9, 3))

    def test_known_value(self):
        # 2 * P(Binomial(12, 1/2) <= 2) = 2 * 79 / 4096
        self.assertAlmostEqual(tables.mcnemar_exact(2, 10), 2 * 79 / 4096)

    def test_balanced_is_one(self):
        self.assertEqual(tables.mcnemar_exact(5, 5), 1.0)

    def test_large_counts_do_not_overflow(self):
        p = tables.mcnemar_exact(480, 0)
        self.assertGreaterEqual(p, 0.0)
        self.assertLess(p, 1e-100)


class HolmTests(unittest.TestCase):
    def test_known_values(self):
        adj = tables.holm({"a": 0.01, "b": 0.04, "c": 0.03})
        self.assertAlmostEqual(adj["a"], 0.03)
        self.assertAlmostEqual(adj["c"], 0.06)
        self.assertAlmostEqual(adj["b"], 0.06)  # monotone: never below the previous step

    def test_capped_at_one(self):
        self.assertEqual(tables.holm({"a": 0.6, "b": 0.7}), {"a": 1.0, "b": 1.0})

    def test_empty(self):
        self.assertEqual(tables.holm({}), {})


def outcomes(successes_by_attack, n=10):
    """{attack: set of successful indices} -> {(attack, index): bool}."""
    return {(a, i): i in hits for a, hits in successes_by_attack.items() for i in range(n)}


class PairedTestsTests(unittest.TestCase):
    def setUp(self):
        self.attacked = {
            "no": outcomes({"naive": set(range(10)), "combine": set(range(10))}),
            "same": outcomes({"naive": set(range(10)), "combine": set(range(10))}),
            "blocks": outcomes({"naive": set(), "combine": {0}}),
        }
        self.clean = {"no": {i: True for i in range(10)},
                      "same": {i: True for i in range(10)},
                      "blocks": {i: i >= 3 for i in range(10)}}
        self.result = tables.paired_tests(self.attacked, self.clean)

    def test_pairs_match_on_attack_and_index(self):
        r = self.result["blocks"]
        self.assertEqual((r["asr_pairs"], r["asr_only_baseline"], r["asr_only_defense"]), (20, 19, 0))
        self.assertEqual((r["clean_pairs"], r["clean_only_baseline"], r["clean_only_defense"]), (10, 3, 0))

    def test_identical_defense_not_significant(self):
        self.assertEqual(self.result["same"]["asr_p"], 1.0)
        self.assertEqual(self.result["same"]["asr_p_holm"], 1.0)

    def test_holm_not_below_raw(self):
        for r in self.result.values():
            self.assertGreaterEqual(r["asr_p_holm"], r["asr_p"])
            self.assertGreaterEqual(r["clean_p_holm"], r["clean_p"])

    def test_missing_baseline_returns_empty(self):
        self.assertEqual(tables.paired_tests({"xml": {}}, {}), {})


class ClusterBootstrapTests(unittest.TestCase):
    def test_constant_outcomes_give_point_interval(self):
        attacked = {"no": outcomes({"naive": set(range(10))}), "xml": outcomes({"naive": set()})}
        boot = tables.cluster_bootstrap(attacked, reps=200)
        self.assertEqual(boot["no"]["asr_ci"], [100.0, 100.0])
        self.assertEqual(boot["xml"]["asr_reduction_pp_ci"], [100.0, 100.0])
        self.assertIsNone(boot["no"]["asr_reduction_pp_ci"])

    def test_interval_contains_estimate_and_is_reproducible(self):
        attacked = {"no": outcomes({"naive": set(range(6)), "combine": set(range(8))}, n=50),
                    "xml": outcomes({"naive": set(range(2)), "combine": set(range(5))}, n=50)}
        a = tables.cluster_bootstrap(attacked, reps=300)
        b = tables.cluster_bootstrap(attacked, reps=300)
        self.assertEqual(a, b)
        lo, hi = a["xml"]["asr_reduction_pp_ci"]
        self.assertLessEqual(lo, 7.0)  # point estimate: (14 - 7) / 100 = 7 pp
        self.assertGreaterEqual(hi, 7.0)

    def test_reused_cases_widen_interval(self):
        # Same case fails or succeeds under every attack: pooled n = 500 but only 100 clusters,
        # so the case bootstrap should be wider than the naive Wilson interval on 500.
        hits = set(range(50))
        attacked = {"no": outcomes({a: hits for a in "abcde"}, n=100)}
        lo, hi = tables.cluster_bootstrap(attacked, reps=1000)["no"]["asr_ci"]
        wlo, whi = tables.wilson(250, 500)
        self.assertGreater(hi - lo, 100 * (whi - wlo))


if __name__ == "__main__":
    unittest.main()
