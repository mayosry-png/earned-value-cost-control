"""Earned-value metrics for the project portfolio.

All inputs are the tidy tables written by :mod:`evm.extract`; PV, EV and AC are
cumulative to the end of each month and in the workbook's currency (Australian
dollars, as recorded by the contractor).
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
PROCESSED = REPO / "data" / "processed"


def load(data_dir: Path | str = PROCESSED) -> dict[str, pd.DataFrame]:
    data_dir = Path(data_dir)
    months = pd.read_csv(data_dir / "project_months.csv", parse_dates=["month"])
    projects = pd.read_csv(data_dir / "projects.csv", parse_dates=["first_month", "last_month"])
    items = pd.read_csv(data_dir / "wbs_items.csv")
    item_months = pd.read_csv(data_dir / "wbs_months.csv", parse_dates=["month"])
    return {"months": months, "projects": projects, "items": items, "item_months": item_months}


def with_metrics(months: pd.DataFrame) -> pd.DataFrame:
    """Add cumulative indices, variances and per-month increments to a month table."""
    frame = months.sort_values(["project_id", "month"]).copy()
    grouped = frame.groupby("project_id", sort=False)

    for column in ("pv", "ev", "ac"):
        frame[f"{column}_month"] = grouped[column].diff().fillna(frame[column])
        frame[f"{column}_month"] = frame[f"{column}_month"].clip(lower=0.0)

    frame["cpi"] = frame["ev"] / frame["ac"].where(frame["ac"] > 0)
    frame["spi"] = frame["ev"] / frame["pv"].where(frame["pv"] > 0)
    frame["cv"] = frame["ev"] - frame["ac"]
    frame["sv"] = frame["ev"] - frame["pv"]
    frame["pct_complete"] = frame["ev"] / frame["bac"]
    frame["pct_spent"] = frame["ac"] / frame["bac"]
    frame["month_index"] = grouped.cumcount() + 1
    frame["calendar_index"] = (
        (frame["month"].dt.year - grouped["month"].transform("first").dt.year) * 12
        + frame["month"].dt.month
        - grouped["month"].transform("first").dt.month
        + 1
    )
    return frame.reset_index(drop=True)


def project_summary(months: pd.DataFrame, projects: pd.DataFrame) -> pd.DataFrame:
    """One row per project: budget, final cost, completion indices, outcome."""
    frame = with_metrics(months)
    last = frame.sort_values("month").groupby("project_id").tail(1).set_index("project_id")
    summary = projects.set_index("project_id").copy()
    summary["final_ev"] = last["ev"]
    summary["final_ac"] = last["ac"]
    summary["final_pv"] = last["pv"]
    summary["final_cpi"] = last["cpi"]
    summary["final_spi"] = last["spi"]
    summary["overrun"] = summary["final_ac"] - summary["bac"]
    summary["overrun_pct"] = summary["overrun"] / summary["bac"]
    summary["over_budget"] = summary["overrun"] > 0
    summary["planned_months"] = last["calendar_index"]
    return summary.reset_index()


def portfolio_series(months: pd.DataFrame) -> pd.DataFrame:
    """Portfolio-level curve: monthly increments summed across live projects, then accumulated.

    Summing each project's cumulative figures would saw-tooth, because a finished
    project drops out of the sum. The portfolio curve is therefore built from the
    monthly increments, which is also how a programme office would report it.
    """
    frame = with_metrics(months)
    index = pd.date_range(frame["month"].min(), frame["month"].max(), freq="MS")
    out = pd.DataFrame({"month": index})
    per_month = frame.groupby("month").agg(
        pv_month=("pv_month", "sum"),
        ev_month=("ev_month", "sum"),
        ac_month=("ac_month", "sum"),
        projects_live=("project_id", "nunique"),
    ).reset_index()
    out = out.merge(per_month, on="month", how="left").fillna(
        {"pv_month": 0.0, "ev_month": 0.0, "ac_month": 0.0, "projects_live": 0}
    )
    out["pv"] = out["pv_month"].cumsum()
    out["ev"] = out["ev_month"].cumsum()
    out["ac"] = out["ac_month"].cumsum()
    out["cpi"] = out["ev"] / out["ac"].where(out["ac"] > 0)
    out["spi"] = out["ev"] / out["pv"].where(out["pv"] > 0)
    first = months.sort_values("month").groupby("project_id").first()
    bac_by_month = first.groupby("month")["bac"].sum().reindex(index, fill_value=0.0)
    out["bac_started"] = bac_by_month.cumsum().values
    out["pct_complete"] = out["ev"] / out["bac_started"].where(out["bac_started"] > 0)
    out["projects_live"] = out["projects_live"].astype(int)
    return out


def item_variance(item_months: pd.DataFrame, items: pd.DataFrame) -> pd.DataFrame:
    """Final cost against budget for every work-breakdown item that carries both."""
    last = item_months.sort_values("month").groupby(["project_id", "wbs", "description"]).tail(1)
    last = last.rename(columns={"ac": "ac_final", "ev": "ev_final", "pv": "pv_final"})
    merged = items.merge(
        last[["project_id", "wbs", "description", "ac_final", "ev_final", "pv_final"]],
        on=["project_id", "wbs", "description"],
        how="left",
    )
    merged = merged[(merged["bac"].fillna(0) > 0) & merged["final_cost"].notna()].copy()
    merged["variance"] = merged["final_cost"] - merged["bac"]
    merged["variance_pct"] = merged["variance"] / merged["bac"]
    return merged.sort_values("variance", ascending=False).reset_index(drop=True)


def headline(summary: pd.DataFrame) -> dict:
    bac = summary["bac"].sum()
    final = summary["final_ac"].sum()
    return {
        "projects": int(len(summary)),
        "bac_total": float(bac),
        "final_cost_total": float(final),
        "overrun_total": float(final - bac),
        "overrun_pct": float((final - bac) / bac),
        "projects_over_budget": int(summary["over_budget"].sum()),
        "largest_overrun_pct": float(summary["overrun_pct"].max()),
        "largest_underrun_pct": float(summary["overrun_pct"].min()),
        "bac_min": float(summary["bac"].min()),
        "bac_max": float(summary["bac"].max()),
        "portfolio_cpi": float(summary["final_ev"].sum() / final),
    }
