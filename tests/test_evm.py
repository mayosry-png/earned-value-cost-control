"""Tests for the earned-value pipeline.

Run with:  python -m unittest discover -s tests -v
(also collects under pytest)
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from evm import forecast, metrics  # noqa: E402


class TestEacFormulas(unittest.TestCase):
    """The five rules on one worked example, so a refactor cannot silently change them."""

    BAC, EV, AC, PV = 1000.0, 400.0, 500.0, 500.0

    def test_known_values(self):
        cases = {
            "budget": 1000.0,
            "cpi": 1250.0,          # BAC / (EV/AC) = 1000 / 0.8
            "atypical": 1100.0,     # 500 + (1000 - 400)
            "composite": 1437.5,    # 500 + 600 / (0.8 * 0.8)
            "weighted": 1250.0,     # 500 + 600 / (0.8*0.8 + 0.2*0.8)
        }
        for method, expected in cases.items():
            with self.subTest(method=method):
                got = forecast.eac_point(self.BAC, self.EV, self.AC, self.PV, method)
                self.assertAlmostEqual(got, expected, places=6)

    def test_performance_rules_return_actual_cost_when_work_is_complete(self):
        # When EV equals BAC there is nothing left to forecast, so every rule that
        # carries actual cost forward must return that cost. The budget rule ignores
        # performance by design and returns BAC.
        for method in ("cpi", "atypical", "composite", "weighted"):
            with self.subTest(method=method):
                got = forecast.eac_point(1000.0, 1000.0, 950.0, 1000.0, method)
                self.assertAlmostEqual(got, 950.0, places=6)
        self.assertAlmostEqual(forecast.eac_point(1000.0, 1000.0, 950.0, 1000.0, "budget"), 1000.0)

    def test_ratio_rules_are_undefined_without_cost(self):
        for method in ("cpi", "composite", "weighted"):
            with self.subTest(method=method):
                self.assertTrue(np.isnan(forecast.eac_point(1000.0, 100.0, 0.0, 100.0, method)))
        self.assertEqual(forecast.eac_point(1000.0, 100.0, 0.0, 100.0, "atypical"), 900.0)

    def test_unknown_rule_is_rejected(self):
        with self.assertRaises(ValueError):
            forecast.eac_point(1, 1, 1, 1, "made-up")


class TestMetrics(unittest.TestCase):
    def setUp(self):
        self.months = pd.DataFrame({
            "project_id": ["X", "X", "X"],
            "month": pd.to_datetime(["2020-01-01", "2020-02-01", "2020-04-01"]),
            "pv": [100.0, 300.0, 400.0],
            "ev": [90.0, 250.0, 380.0],
            "ac": [100.0, 280.0, 420.0],
            "bac": [400.0, 400.0, 400.0],
        })

    def test_increments_reconstruct_the_cumulative_totals(self):
        frame = metrics.with_metrics(self.months)
        self.assertAlmostEqual(frame["pv_month"].sum(), 400.0)
        self.assertAlmostEqual(frame["ev_month"].sum(), 380.0)
        self.assertAlmostEqual(frame["ac_month"].sum(), 420.0)

    def test_indices_and_variances(self):
        frame = metrics.with_metrics(self.months)
        last = frame.iloc[-1]
        self.assertAlmostEqual(last["cpi"], 380.0 / 420.0)
        self.assertAlmostEqual(last["spi"], 380.0 / 400.0)
        self.assertAlmostEqual(last["cv"], 380.0 - 420.0)
        self.assertAlmostEqual(last["sv"], 380.0 - 400.0)

    def test_calendar_index_follows_the_gap_in_months(self):
        frame = metrics.with_metrics(self.months)
        self.assertEqual(frame["calendar_index"].tolist(), [1, 2, 4])

    def test_restated_month_never_produces_a_negative_increment(self):
        months = self.months.copy()
        months.loc[2, "ev"] = 240.0  # a later workbook total below the previous one
        frame = metrics.with_metrics(months)
        self.assertGreaterEqual(frame["ev_month"].min(), 0.0)

    def test_portfolio_curve_accumulates_increments(self):
        portfolio = metrics.portfolio_series(self.months)
        self.assertAlmostEqual(portfolio["pv"].iloc[-1], 400.0)
        self.assertAlmostEqual(portfolio["bac_started"].iloc[-1], 400.0)
        self.assertEqual(len(portfolio), 4)  # Jan, Feb, Mar, Apr: March carries zeros


class TestBacktest(unittest.TestCase):
    def setUp(self):
        self.months = pd.DataFrame({
            "project_id": ["Y"] * 4,
            "month": pd.to_datetime(["2021-01-01", "2021-02-01", "2021-03-01", "2021-04-01"]),
            "pv": [250.0, 500.0, 750.0, 1000.0],
            "ev": [200.0, 500.0, 800.0, 1000.0],
            "ac": [260.0, 550.0, 820.0, 1100.0],
            "bac": [1000.0] * 4,
        })

    def test_final_month_is_not_scored(self):
        frame = forecast.backtest(self.months)
        scored_months = frame["month"].unique()
        self.assertNotIn(pd.Timestamp("2021-04-01"), scored_months)

    def test_error_is_measured_against_the_true_final_cost(self):
        frame = forecast.backtest(self.months)
        row = frame[(frame["method"] == "atypical") & (frame["month"] == "2021-02-01")].iloc[0]
        self.assertAlmostEqual(row["final_cost"], 1100.0)
        self.assertAlmostEqual(row["eac"], 550.0 + 500.0)
        self.assertAlmostEqual(row["pct_error"], (1050.0 - 1100.0) / 1100.0)

    def test_progress_buckets_cover_every_scored_month(self):
        frame = forecast.backtest(self.months)
        self.assertFalse(frame["bucket"].isna().any())
        self.assertTrue(set(frame["bucket"].astype(str)) <= set(forecast.BUCKET_LABELS))

    def test_uncertainty_band_is_ordered(self):
        frame = forecast.backtest(self.months)
        band = forecast.uncertainty(frame, "atypical", forecast.BUCKET_LABELS[0], 1000.0, 1000.0)
        if band["n"] >= 5:
            self.assertLessEqual(band["p10"], band["p50"])
            self.assertLessEqual(band["p50"], band["p90"])


class TestPublishedWorkbooks(unittest.TestCase):
    """Checks against the extracted data: the parser must reproduce the workbooks' own totals."""

    @classmethod
    def setUpClass(cls):
        processed = REPO / "data" / "processed"
        if not (processed / "validation.json").exists():
            raise unittest.SkipTest("processed data missing - run python -m evm.extract")
        cls.validation = json.loads((processed / "validation.json").read_text())
        cls.projects = pd.read_csv(processed / "projects.csv")
        cls.months = pd.read_csv(processed / "project_months.csv", parse_dates=["month"])

    def test_every_project_has_a_positive_budget_and_final_cost(self):
        self.assertTrue((self.projects["bac"] > 0).all())
        self.assertTrue((self.projects["final_cost"] > 0).all())

    def test_months_are_strictly_increasing_per_project(self):
        for project_id, frame in self.months.groupby("project_id"):
            with self.subTest(project=project_id):
                self.assertTrue(frame["month"].is_monotonic_increasing)

    def test_item_sums_match_the_workbook_totals(self):
        for project_id, check in self.validation.items():
            with self.subTest(project=project_id):
                self.assertLess(check["bac_rel_diff"], 0.03, "budget total drifts from the workbook")
                self.assertLess(check["final_cost_rel_diff"], 0.03, "final cost drifts from the workbook")

    def test_monthly_totals_agree_where_the_workbook_reports_them(self):
        exact = [p for p, c in self.validation.items()
                 if c.get("item_vs_total_max_rel_diff", {}).get("pv") == 0.0]
        self.assertGreaterEqual(len(exact), 6)
        for project_id in exact:
            check = self.validation[project_id]["item_vs_total_max_rel_diff"]
            with self.subTest(project=project_id):
                self.assertLess(max(check.values()), 0.02)

    def test_cumulative_values_never_fall_below_zero(self):
        for column in ("pv", "ev", "ac"):
            self.assertTrue((self.months[column] >= 0).all())

    def test_eight_projects_are_present(self):
        self.assertEqual(self.projects["project_id"].nunique(), 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
