"""Static charts for the README and the notebook.

Every figure is drawn from the artefacts in ``reports/`` produced by
:mod:`evm.analyze`, so the pictures and the tables cannot disagree.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

from . import analyze as A
from . import metrics as M

REPO = Path(__file__).resolve().parents[2]
FIGURES = REPO / "reports" / "figures"

INK = "#1b2a3a"
GRID = "#d8dee6"
PV = "#8fa6bf"
EV = "#1f6f8b"
AC = "#c1553b"
BAND = "#c9d6e3"
ACCENT = "#b8860b"

plt.rcParams.update({
    "figure.dpi": 160,
    "savefig.dpi": 160,
    "font.size": 9,
    "axes.edgecolor": GRID,
    "axes.labelcolor": INK,
    "text.color": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "axes.titlesize": 10,
    "axes.titleweight": "bold",
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "legend.frameon": False,
})


def _money(axis, scale=1e6, unit="M"):
    axis.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v / scale:,.1f}{unit}"))


def _save(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    path = FIGURES / name
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    # an SVG copy so the figures can live in the repository as text files
    fig.savefig(path.with_suffix(".svg"), bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def portfolio_scurve(result) -> Path:
    portfolio = result["portfolio"]
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(8.4, 6.0), height_ratios=[2, 1], sharex=True)
    top.plot(portfolio["month"], portfolio["pv"], color=PV, lw=2, label="Planned value")
    top.plot(portfolio["month"], portfolio["ev"], color=EV, lw=2, label="Earned value")
    top.plot(portfolio["month"], portfolio["ac"], color=AC, lw=2, label="Actual cost")
    top.set_title("Eight concurrent projects: cumulative planned value, earned value and actual cost")
    top.set_ylabel("AUD, cumulative")
    _money(top)
    top.legend(loc="lower right")
    last = portfolio.iloc[-1]
    top.text(0.01, 0.97,
             f"cumulative CPI {last['cpi']:.3f}   SPI {last['spi']:.3f}   "
             f"{last['ac'] / 1e6:,.2f}M spent of {last['bac_started'] / 1e6:,.2f}M budgeted",
             transform=top.transAxes, va="top", fontsize=8.5, color=INK)

    width = 20
    bottom.bar(portfolio["month"], portfolio["pv_month"], width=width, color=PV, label="Planned per month")
    bottom.bar(portfolio["month"], portfolio["ac_month"], width=width * 0.62, color=AC, label="Actual per month")
    bottom.set_ylabel("AUD per month")
    _money(bottom)
    bottom.legend(loc="upper right", ncol=2)
    bottom.set_title("Monthly increments", loc="left", fontsize=9)
    fig.autofmt_xdate()
    return _save(fig, "01_portfolio_scurve.png")


def project_indices(result) -> Path:
    months = M.with_metrics(M.load()["months"])
    projects = sorted(months["project_id"].unique())
    fig, axes = plt.subplots(2, 4, figsize=(11.0, 5.2), sharex=False, sharey=True)
    for axis, project_id in zip(axes.ravel(), projects):
        frame = months[months["project_id"] == project_id].sort_values("month")
        axis.plot(frame["calendar_index"], frame["cpi"], color=EV, lw=1.8, label="CPI")
        axis.plot(frame["calendar_index"], frame["spi"], color=ACCENT, lw=1.8, label="SPI")
        axis.axhline(1.0, color=INK, lw=0.8, ls=":")
        axis.set_title(f"{project_id}  BAC {frame['bac'].iloc[0] / 1e6:,.2f}M", fontsize=8.5)
        axis.set_ylim(0.45, 1.6)
        axis.xaxis.set_major_locator(mtick.MaxNLocator(integer=True))
        axis.set_xlabel("month of project", fontsize=7.5)
        axis.tick_params(labelsize=7)
    axes[0, 0].set_ylabel("index")
    axes[0, 0].legend(loc="lower right", fontsize=7)
    fig.suptitle("Cost performance index and schedule performance index, month by month", fontsize=10, fontweight="bold")
    fig.tight_layout()
    return _save(fig, "02_project_indices.png")


def final_vs_budget(result) -> Path:
    summary = result["summary"].sort_values("overrun_pct")
    fig, axis = plt.subplots(figsize=(8.4, 4.4))
    y = np.arange(len(summary))
    axis.barh(y - 0.2, summary["bac"], height=0.38, color=PV, label="Budget at completion (BAC)")
    axis.barh(y + 0.2, summary["final_ac"], height=0.38, color=AC, label="Final actual cost")
    axis.set_yticks(y, [f"{r.project_id}  {r.project_name}" for r in summary.itertuples()], fontsize=8)
    for position, row in enumerate(summary.itertuples()):
        axis.text(max(row.bac, row.final_ac) * 1.01, position,
                  f"{row.overrun_pct:+.1%}", va="center", fontsize=8,
                  color=AC if row.overrun_pct > 0 else EV)
    axis.set_xlabel("AUD")
    axis.xaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v / 1e6:,.1f}M"))
    axis.set_title("Final cost against budget, eight completed projects")
    axis.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, fontsize=8)
    axis.set_xlim(0, summary[["bac", "final_ac"]].max().max() * 1.18)
    return _save(fig, "03_final_vs_budget.png")


def eac_accuracy(result) -> Path:
    accuracy = result["accuracy"]
    order = accuracy[accuracy["bucket"] == "all months"].sort_values("mape")["method"].tolist()
    overall = accuracy[accuracy["bucket"] == "all months"].set_index("method").loc[order]
    bands = accuracy[accuracy["bucket"] != "all months"]

    fig, (left, right) = plt.subplots(1, 2, figsize=(11.0, 4.4), width_ratios=[1, 1.35])
    palette = {"atypical": EV, "budget": PV, "cpi": ACCENT, "weighted": "#7d8fa1", "composite": AC}
    left.barh(overall.index, overall["mape"] * 100, color=[palette[m] for m in overall.index])
    for position, (method, row) in enumerate(overall.iterrows()):
        left.text(row["mape"] * 100 + 0.2, position, f"{row['mape']:.1%}  (n={int(row['n'])})", va="center", fontsize=8)
    left.set_xlabel("mean absolute percentage error, %")
    left.set_title("All scored months")
    left.invert_yaxis()

    band_order = ["under 35% complete", "35-55% complete", "55-75% complete", "75%+ complete"]
    width = 0.15
    palette = {"atypical": EV, "budget": PV, "cpi": ACCENT, "weighted": "#7d8fa1", "composite": AC}
    for position, method in enumerate(order):
        values = [bands[(bands["method"] == method) & (bands["bucket"] == b)]["mape"].mean() * 100 for b in band_order]
        offset = (position - (len(order) - 1) / 2) * width
        right.bar(np.arange(len(band_order)) + offset, values, width=width, label=method,
                  color=palette[method])
    right.set_xticks(np.arange(len(band_order)), ["<35%", "35-55%", "55-75%", "75%+"])
    right.set_xlabel("earned progress when the forecast was made")
    right.set_ylabel("MAPE, %")
    right.set_title("Error by stage of the project")
    right.legend(fontsize=7.5, ncol=2)
    fig.suptitle("Forecast accuracy: the rules scored against the cost each project actually finished at",
                 fontsize=10, fontweight="bold")
    fig.tight_layout()
    return _save(fig, "04_eac_accuracy.png")


def forecast_band(result, project_id: str = "P06") -> Path:
    paths = result["paths"]
    frame = paths[(paths["project_id"] == project_id) & (paths["method"] == "atypical")].sort_values("month")
    final_cost = frame["final_cost"].iloc[0]
    bac = result["summary"].set_index("project_id").loc[project_id, "bac"]

    fig, axis = plt.subplots(figsize=(8.4, 4.4))
    axis.fill_between(frame["month"], frame["p10"], frame["p90"], color=BAND, alpha=0.85,
                      label="80% band from this rule's own errors")
    axis.plot(frame["month"], frame["eac"], color=EV, lw=2, label="EAC = AC + (BAC - EV)")
    axis.axhline(bac, color=PV, lw=1.4, ls="--", label="budget at completion")
    axis.axhline(final_cost, color=AC, lw=1.6, label=f"actual final cost {final_cost / 1e6:,.2f}M")
    axis.set_ylabel("AUD")
    _money(axis)
    axis.set_title(f"{project_id}: what the simplest rule would have forecast, month by month")
    axis.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, fontsize=8)
    fig.autofmt_xdate()
    return _save(fig, "05_forecast_band.png")


def workpackage_variance(result, top: int = 12) -> Path:
    items = result["items"].copy()
    items["abs_var"] = items["variance"].abs()
    top_items = items.nlargest(top, "abs_var").sort_values("variance")
    fig, axis = plt.subplots(figsize=(8.6, 5.0))
    colors = [AC if v > 0 else EV for v in top_items["variance"]]
    axis.barh([f"{r.project_id}  {r.description[:38]}" for r in top_items.itertuples()],
              top_items["variance"], color=colors)
    axis.axvline(0, color=INK, lw=0.8)
    axis.set_xlabel("final cost minus budget, AUD")
    axis.xaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v / 1e3:,.0f}k"))
    axis.set_title("Largest work-package variances (red over budget, blue under)")
    axis.tick_params(axis="y", labelsize=7.5)
    return _save(fig, "06_workpackage_variance.png")


def build_all(result=None) -> list[Path]:
    result = result or A.run()
    return [
        portfolio_scurve(result),
        project_indices(result),
        final_vs_budget(result),
        eac_accuracy(result),
        forecast_band(result),
        workpackage_variance(result),
    ]


if __name__ == "__main__":
    for path in build_all():
        print(path.relative_to(REPO))
