"""Estimate-at-completion (EAC) forecasts and the backtest that scores them.

Five forecast rules are compared. Each is a standard earned-value formula (PMI
practice); the point of the backtest is that these rules are cheap to compute and
easy to trust, so the repository measures how wrong each one actually was on eight
completed projects instead of asserting one is best.

    budget      EAC = BAC                                (ignore performance)
    cpi         EAC = BAC / CPI                          (cost performance persists)
    atypical    EAC = AC + (BAC - EV)                    (variance never repeats)
    composite   EAC = AC + (BAC - EV) / (CPI x SPI)      (cost and schedule persist)
    weighted    EAC = AC + (BAC - EV) / (0.8 CPI + 0.2 SPI)

Because every project in the portfolio is finished, the true final cost is known.
Each rule is therefore scored against reality at every month of every project, and
the resulting error distribution is what the dashboard quotes as uncertainty.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

METHODS = {
    "budget": "EAC = BAC",
    "cpi": "EAC = BAC / CPI",
    "atypical": "EAC = AC + (BAC - EV)",
    "composite": "EAC = AC + (BAC - EV) / (CPI x SPI)",
    "weighted": "EAC = AC + (BAC - EV) / (0.8 CPI + 0.2 SPI)",
}

PROGRESS_BUCKETS = [(0.0, 0.35), (0.35, 0.55), (0.55, 0.75), (0.75, 1.01)]
BUCKET_LABELS = ["under 35% complete", "35-55% complete", "55-75% complete", "75%+ complete"]


def eac_point(bac: float, ev: float, ac: float, pv: float, method: str) -> float:
    """One forecast rule, applied to one month's cumulative figures."""
    remaining = bac - ev
    cpi = ev / ac if ac > 0 else np.nan
    spi = ev / pv if pv > 0 else np.nan
    if method == "budget":
        return bac
    if method == "cpi":
        return bac / cpi if cpi and not np.isnan(cpi) else np.nan
    if method == "atypical":
        return ac + remaining
    if method == "composite":
        if not cpi or not spi or np.isnan(cpi) or np.isnan(spi):
            return np.nan
        return ac + remaining / (cpi * spi)
    if method == "weighted":
        if not cpi or not spi or np.isnan(cpi) or np.isnan(spi):
            return np.nan
        return ac + remaining / (0.8 * cpi + 0.2 * spi)
    raise ValueError(f"unknown method {method!r}")


def eac_row(row: pd.Series) -> dict[str, float]:
    return {m: eac_point(row["bac"], row["ev"], row["ac"], row["pv"], m) for m in METHODS}


def backtest(months: pd.DataFrame, min_progress: float = 0.05,
             max_progress: float = 0.98) -> pd.DataFrame:
    """Score every rule at every observed month of every project.

    A month is scored once at least ``min_progress`` of the budget has been earned
    and some cost has been booked, because the ratios are undefined before that. The
    last month of a project is excluded: there EV equals BAC and every rule returns
    the actual cost, so scoring it would only flatter the rules. The truth for a
    project is its cost at the last observed month.
    """
    rows = []
    for project_id, frame in months.groupby("project_id"):
        frame = frame.sort_values("month").reset_index(drop=True)
        final_cost = float(frame["ac"].iloc[-1])
        bac = float(frame["bac"].iloc[0])
        for _, row in frame.iterrows():
            if row["ev"] <= 0 or row["ac"] <= 0 or row["pv"] <= 0:
                continue
            progress = row["ev"] / bac
            if progress < min_progress or progress > max_progress:
                continue
            for method, forecast in eac_row(row).items():
                if forecast is None or np.isnan(forecast) or forecast <= 0:
                    continue
                rows.append({
                    "project_id": project_id,
                    "month": row["month"],
                    "progress": progress,
                    "method": method,
                    "eac": forecast,
                    "final_cost": final_cost,
                    "bac": bac,
                    "pct_error": (forecast - final_cost) / final_cost,
                    "log_error": float(np.log(forecast / final_cost)),
                })
    out = pd.DataFrame(rows)
    edges = [b[0] for b in PROGRESS_BUCKETS] + [PROGRESS_BUCKETS[-1][1]]
    out["bucket"] = pd.cut(out["progress"], edges, labels=BUCKET_LABELS, include_lowest=True, right=False)
    return out


def accuracy(backtest_frame: pd.DataFrame) -> pd.DataFrame:
    """Mean absolute percentage error and bias per rule, overall and by progress band."""
    table = backtest_frame.groupby(["method", "bucket"], observed=True).agg(
        n=("pct_error", "size"),
        mape=("pct_error", lambda s: float(np.mean(np.abs(s)))),
        bias=("pct_error", "mean"),
        p90_abs=("pct_error", lambda s: float(np.quantile(np.abs(s), 0.90))),
    ).reset_index()
    overall = backtest_frame.groupby("method").agg(
        n=("pct_error", "size"),
        mape=("pct_error", lambda s: float(np.mean(np.abs(s)))),
        bias=("pct_error", "mean"),
        p90_abs=("pct_error", lambda s: float(np.quantile(np.abs(s), 0.90))),
    ).reset_index()
    overall["bucket"] = "all months"
    return pd.concat([overall, table], ignore_index=True)


def uncertainty(backtest_frame: pd.DataFrame, method: str, bucket: str, point: float,
                bac: float, draws: int = 10000, seed: int = 20261208) -> dict:
    """Predictive band for one rule, from the rule's own historical errors.

    Two sources of error are combined: the spread of the rule's log errors in the same
    progress band (how far off a single project can land) and the uncertainty in the
    band's own mean and spread, obtained by resampling. The result answers "if this
    rule were applied to another project at this stage, where would its final cost
    probably land", not "how precise is the average correction".
    """
    subset = backtest_frame[(backtest_frame["method"] == method) & (backtest_frame["bucket"] == bucket)]
    errors = subset["log_error"].to_numpy()
    if errors.size < 5:
        return {"n": int(errors.size), "p10": np.nan, "p50": np.nan, "p90": np.nan, "prob_over_bac": np.nan}
    rng = np.random.default_rng(seed)
    index = rng.integers(0, errors.size, size=(draws, errors.size))
    resampled = errors[index]
    means = resampled.mean(axis=1)
    spreads = resampled.std(axis=1, ddof=1)
    simulated = point * np.exp(rng.normal(means, np.maximum(spreads, 1e-9)))
    return {
        "n": int(errors.size),
        "p10": float(np.quantile(simulated, 0.10)),
        "p50": float(np.quantile(simulated, 0.50)),
        "p90": float(np.quantile(simulated, 0.90)),
        "prob_over_bac": float(np.mean(simulated > bac)),
    }


def bucket_for(progress: float) -> str:
    for (low, high), label in zip(PROGRESS_BUCKETS, BUCKET_LABELS):
        if low <= progress < high:
            return label
    return BUCKET_LABELS[-1]
