"""Produce every number the README, the notebook and the dashboard quote.

One entry point, one set of artefacts. The dashboard, the notebook and the README
tables all read these files, so a number cannot drift between them.

Outputs (in reports/):
    project_summary.csv   one row per project: BAC, final cost, final CPI/SPI, outcome
    portfolio_months.csv  portfolio-level monthly PV/EV/AC, CPI, SPI
    eac_accuracy.csv      error of each forecast rule, overall and by progress band
    forecast_paths.csv    every rule's forecast at every month of every project,
                          with the bootstrap band for that progress band
    method_compare.csv    paired comparison of the two leading rules
    item_variance.csv     final cost against budget per work-breakdown item
    summary.json          headline figures used in the README
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import forecast as F
from . import metrics as M

REPO = Path(__file__).resolve().parents[2]
REPORTS = REPO / "reports"


def forecast_paths(months: pd.DataFrame, backtest_frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, row in months.iterrows():
        if row["ev"] <= 0 or row["ac"] <= 0 or row["pv"] <= 0:
            continue
        progress = row["ev"] / row["bac"]
        bucket = F.bucket_for(progress)
        for method in F.METHODS:
            point = F.eac_point(row["bac"], row["ev"], row["ac"], row["pv"], method)
            if point is None or np.isnan(point):
                continue
            band = F.uncertainty(backtest_frame, method, bucket, point, row["bac"])
            if row["bac"] - row["ev"] <= 0.005 * row["bac"]:
                # In the last month the remaining work is negligible, so the forecast is
                # the actual cost and the band collapses to a point by construction.
                band = {"n": band["n"], "p10": point, "p50": point, "p90": point,
                        "prob_over_bac": 1.0 if point > row["bac"] else 0.0}
            rows.append({
                "project_id": row["project_id"],
                "month": row["month"],
                "progress": progress,
                "bucket": bucket,
                "method": method,
                "eac": point,
                "p10": band["p10"],
                "p50": band["p50"],
                "p90": band["p90"],
                "band_n": band["n"],
                "prob_over_bac": band["prob_over_bac"],
            })
    return pd.DataFrame(rows)


def paired_compare(backtest_frame: pd.DataFrame, a: str, b: str, draws: int = 10000,
                   seed: int = 7) -> dict:
    """Bootstrap the difference in absolute error between two rules.

    Errors are paired on the same project-month, so the comparison asks: on the same
    set of forecasts, how much better was rule A than rule B? With eight projects the
    answer can easily straddle zero, and then the honest report is "no clear winner".
    """
    wide = backtest_frame[backtest_frame["method"].isin([a, b])].pivot_table(
        index=["project_id", "month"], columns="method", values="pct_error"
    ).dropna()
    diff = wide[a].abs() - wide[b].abs()
    rng = np.random.default_rng(seed)
    sample = rng.choice(diff.to_numpy(), size=(draws, diff.size), replace=True).mean(axis=1)
    return {
        "a": a,
        "b": b,
        "n_pairs": int(diff.size),
        "mean_abs_error_a": float(wide[a].abs().mean()),
        "mean_abs_error_b": float(wide[b].abs().mean()),
        "mean_difference": float(diff.mean()),
        "ci_low": float(np.quantile(sample, 0.025)),
        "ci_high": float(np.quantile(sample, 0.975)),
        "prob_a_better": float(np.mean(sample < 0)),
    }


def run(data_dir: Path | str = M.PROCESSED, reports_dir: Path | str = REPORTS) -> dict:
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)

    data = M.load(data_dir)
    months = M.with_metrics(data["months"])
    summary = M.project_summary(data["months"], data["projects"])
    head = M.headline(summary)
    portfolio = M.portfolio_series(data["months"])
    items = M.item_variance(data["item_months"], data["items"])

    backtest_frame = F.backtest(data["months"])
    accuracy = F.accuracy(backtest_frame)
    paths = forecast_paths(months, backtest_frame)

    finals = data["months"].sort_values("month").groupby("project_id")["ac"].last()
    paths["final_cost"] = paths["project_id"].map(finals)

    overall = accuracy[accuracy["bucket"] == "all months"].sort_values("mape")
    best, worst = overall.iloc[0], overall.iloc[-1]
    compare = paired_compare(backtest_frame, "atypical", "cpi")
    compare_worst = paired_compare(backtest_frame, "atypical", "composite")

    mid_band = paths[(paths["method"] == "atypical") & (paths["bucket"] == "35-55% complete")]
    band_width = float(((mid_band["p90"] - mid_band["p10"]) / mid_band["p50"]).median())

    head.update({
        "best_rule": str(best["method"]),
        "best_rule_mape": float(best["mape"]),
        "best_rule_bias": float(best["bias"]),
        "best_rule_n": int(best["n"]),
        "worst_rule": str(worst["method"]),
        "worst_rule_mape": float(worst["mape"]),
        "scored_project_months": int(backtest_frame[["project_id", "month"]].drop_duplicates().shape[0]),
        "scored_forecasts": int(len(backtest_frame)),
        "median_band_width_midproject": band_width,
    })

    summary.to_csv(reports_dir / "project_summary.csv", index=False, date_format="%Y-%m-%d")
    portfolio.to_csv(reports_dir / "portfolio_months.csv", index=False, date_format="%Y-%m-%d")
    accuracy.to_csv(reports_dir / "eac_accuracy.csv", index=False)
    paths.to_csv(reports_dir / "forecast_paths.csv", index=False, date_format="%Y-%m-%d")
    items.to_csv(reports_dir / "item_variance.csv", index=False)
    pd.DataFrame([compare, compare_worst]).to_csv(reports_dir / "method_compare.csv", index=False)
    (reports_dir / "summary.json").write_text(json.dumps(head, indent=2))
    return {"headline": head, "summary": summary, "accuracy": accuracy, "paths": paths,
            "items": items, "compare": (compare, compare_worst), "portfolio": portfolio,
            "backtest": backtest_frame}


if __name__ == "__main__":
    result = run()
    print(json.dumps(result["headline"], indent=2))
    print()
    print(result["accuracy"].round(4).to_string(index=False))
    print()
    for c in result["compare"]:
        print(c)
