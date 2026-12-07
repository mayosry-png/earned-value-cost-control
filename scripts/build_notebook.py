"""Build notebooks/evm_analysis.ipynb, then execute it.

The notebook is generated rather than hand-edited so that it stays in step with the
package: every table and figure in it comes from the same functions the README and
the dashboard use.
"""
from __future__ import annotations

from pathlib import Path

import nbformat as nbf

REPO = Path(__file__).resolve().parents[1]
TARGET = REPO / "notebooks" / "evm_analysis.ipynb"

SETUP = """import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd().parent / "src"))
import pandas as pd
from IPython.display import Markdown, Image, display

from evm import analyze, figures, forecast, metrics

pd.set_option("display.width", 140)
pd.set_option("display.max_columns", 40)
pd.set_option("display.float_format", lambda v: f"{v:,.3f}")

result = analyze.run()
head = result["headline"]
summary = result["summary"]
accuracy = result["accuracy"]
paths = result["paths"]
items = result["items"]
print("artefacts rebuilt in reports/")"""


def md(text: str):
    return nbf.v4.new_markdown_cell(text)


def code(text: str):
    return nbf.v4.new_code_cell(text)


cells = [
    md("""# Cost control on eight real construction projects

Earned value analysis of a contractor's portfolio: planned value, earned value and actual cost
month by month, the cost and schedule performance indices they imply, variance by work package,
and a forecast of the final cost that is tested against what the projects actually cost.

**The data are real and published.** Eight completed civil construction projects from a Queensland
contractor, released by Thiele, Ryan and Abbasi (2020) on figshare under CC BY 4.0
(DOI `10.6084/m9.figshare.12998822`, described in *Data in Brief* 34:106659). No simulated or
filled-in figures appear anywhere in this notebook.

Everything below is recomputed from `data/processed/`, which `python -m evm.extract` builds from
the published workbooks. The workbook is the contractor's own monthly cost report, so PV, EV and AC
are its numbers, not a reconstruction."""),
    code(SETUP),
    md("""## 1. The portfolio

Each project carries a budget at completion (BAC) from a bottom-up estimate. The workbooks record
monthly planned value, earned value and actual cost, cumulative from the project start."""),
    code("""table = summary[["project_id", "project_name", "bac", "final_ac", "overrun_pct",
                    "final_cpi", "final_spi", "months_observed"]].copy()
table.columns = ["project", "name", "BAC (AUD)", "final cost (AUD)", "against budget",
                 "CPI", "SPI", "months"]
table["against budget"] = table["against budget"].map(lambda v: f"{v:+.1%}")
table["BAC (AUD)"] = table["BAC (AUD)"].map(lambda v: f"{v:,.0f}")
table["final cost (AUD)"] = table["final cost (AUD)"].map(lambda v: f"{v:,.0f}")
display(table.reset_index(drop=True))

display(Markdown(
    f"Across the eight projects the budget totalled **{head['bac_total']:,.0f} AUD** and the work "
    f"finished at **{head['final_cost_total']:,.0f} AUD**, {head['overrun_pct']:+.1%}. "
    f"**{head['projects_over_budget']} of {head['projects']}** projects finished above their budget; "
    f"the largest overrun was {head['largest_overrun_pct']:+.1%} and the largest underrun "
    f"{head['largest_underrun_pct']:+.1%}. The portfolio CPI at completion was "
    f"{head['portfolio_cpi']:.3f}."
))"""),
    md("""The portfolio curve is built from monthly increments summed across the projects that were live,
then accumulated: summing each project's cumulative figures would saw-tooth as projects finished.
The flat stretch in 2013-2014 is a real gap between the 2011-12 portfolio and the two later projects."""),
    code("""display(Image(filename=str(figures.portfolio_scurve(result))))
portfolio = result["portfolio"]
display(portfolio.loc[portfolio["month"].isin(portfolio["month"].iloc[::6])]
        [["month", "pv", "ev", "ac", "cpi", "spi", "projects_live"]].reset_index(drop=True))"""),
    md("""## 2. Cost and schedule performance month by month

CPI = EV / AC and SPI = EV / PV. Both are 1.00 when the project is earning exactly its plan at
exactly its budget. SPI returns to 1.00 in a project's last month by construction, because the plan
is finished by then; what matters is the path, not the endpoint."""),
    code("""display(Image(filename=str(figures.project_indices(result))))

months = metrics.with_metrics(metrics.load()["months"])
mid = []
for project_id, frame in months.groupby("project_id"):
    frame = frame.sort_values("month")
    point = frame.iloc[(frame["pct_complete"] - 0.5).abs().argsort()[:1]].iloc[0]
    mid.append({"project": project_id, "month near half-way": point["month"].strftime("%Y-%m"),
                "complete then": point["pct_complete"], "CPI then": point["cpi"],
                "CPI at completion": summary.set_index("project_id").loc[project_id, "final_cpi"]})
mid = pd.DataFrame(mid)
mid["gap"] = (mid["CPI then"] - mid["CPI at completion"]).abs()
display(mid.round(3).reset_index(drop=True))
display(Markdown(
    f"The half-way CPI and the final CPI correlate at **{mid['CPI then'].corr(mid['CPI at completion']):.2f}** "
    f"(n={len(mid)} projects) with a mean absolute gap of **{mid['gap'].mean():.3f}**. With eight projects "
    f"that is suggestive, not conclusive."
))"""),
    md("""## 3. Forecasting the final cost

Five rules, all standard earned-value practice:

| rule | formula | what it assumes |
|---|---|---|
| budget | EAC = BAC | performance so far tells you nothing |
| cpi | EAC = BAC / CPI | cost performance persists to the end |
| atypical | EAC = AC + (BAC - EV) | the variance so far never repeats |
| composite | EAC = AC + (BAC - EV) / (CPI x SPI) | cost and schedule performance both persist |
| weighted | EAC = AC + (BAC - EV) / (0.8 CPI + 0.2 SPI) | cost performance dominates, schedule still matters |

Every project here is finished, so the true final cost is known and each rule can be scored."""),
    code("""rules = pd.DataFrame([{"rule": k, "formula": v} for k, v in forecast.METHODS.items()])
display(rules)

scored = accuracy[accuracy["bucket"] == "all months"].sort_values("mape").rename(columns={"method": "rule"}).copy()
scored["MAPE"] = scored["mape"].map(lambda v: f"{v:.1%}")
scored["mean bias"] = scored["bias"].map(lambda v: f"{v:+.1%}")
scored["90th pct abs error"] = scored["p90_abs"].map(lambda v: f"{v:.1%}")
display(scored[["rule", "n", "MAPE", "mean bias", "90th pct abs error"]].reset_index(drop=True))
display(Image(filename=str(figures.eac_accuracy(result))))"""),
    code("""display(Markdown(
    f"Best rule on this portfolio: **{head['best_rule']}** with a mean absolute error of "
    f"{head['best_rule_mape']:.1%} over {head['scored_project_months']} project-months; worst: "
    f"**{head['worst_rule']}** at {head['worst_rule_mape']:.1%}."
))

compare = pd.DataFrame(result["compare"])
compare["A MAPE"] = compare["mean_abs_error_a"].map(lambda v: f"{v:.1%}")
compare["B MAPE"] = compare["mean_abs_error_b"].map(lambda v: f"{v:.1%}")
compare["difference"] = compare["mean_difference"].map(lambda v: f"{v * 100:+.1f} pp")
compare["95% interval"] = [f"[{lo * 100:+.1f}, {hi * 100:+.1f}] pp"
                           for lo, hi in zip(compare["ci_low"], compare["ci_high"])]
compare["P(A better)"] = compare["prob_a_better"].map(lambda v: f"{v:.1%}")
display(compare[["a", "b", "n_pairs", "A MAPE", "B MAPE", "difference", "95% interval", "P(A better)"]]
        .reset_index(drop=True))
display(Markdown(
    "Both intervals sit below zero, so the simpler rule was better on the same forecasts. "
    "The gap against the composite rule is wide; the gap against the CPI rule is small enough that "
    "a different eight projects could reverse it."
))"""),
    md("""## 4. How wide is the forecast, really?

A point estimate is not a decision tool. For each rule and each stage of a project, the rule's own
log errors on this portfolio are resampled to produce a predictive interval: where a *single*
project's final cost would plausibly land if the rule were applied at that stage, not how precisely
the average correction is known."""),
    code("""display(Image(filename=str(figures.forecast_band(result, "P06"))))

example = paths[(paths["project_id"] == "P06") & (paths["method"] == "atypical")].copy()
example["complete"] = example["progress"].map(lambda v: f"{v:.0%}")
for column in ("eac", "p10", "p90", "final_cost"):
    example[column] = example[column].map(lambda v: f"{v:,.0f}")
display(example[["month", "complete", "bucket", "eac", "p10", "p90", "final_cost", "band_n"]]
        .reset_index(drop=True))
display(Markdown(
    f"At half-way through a project the 80% band spans about "
    f"**{head['median_band_width_midproject']:.0%} of the central estimate**. That is the honest "
    f"width of a forecast made from one month of cost data."
))"""),
    md("""## 5. Where the money actually moved

Variance by work package is what a cost controller acts on: the project-level CPI says a job is in
trouble, the work-package variances say where. Quantity changes dominate several of the largest
moves, which is why a package that was cut back shows a large negative variance."""),
    code("""display(Image(filename=str(figures.workpackage_variance(result))))

top = items.reindex(items["variance"].abs().sort_values(ascending=False).index).head(12)
top = top.assign(**{
    "budget": top["bac"].map(lambda v: f"{v:,.0f}"),
    "final": top["final_cost"].map(lambda v: f"{v:,.0f}"),
    "variance": top["variance"].map(lambda v: f"{v:+,.0f}"),
    "variance %": top["variance_pct"].map(lambda v: f"{v:+.0%}"),
})
display(top[["project_id", "description", "budget", "final", "variance", "variance %"]].reset_index(drop=True))
display(Markdown(
    f"The work packages shown carry {len(items)} items with a positive budget. Their variances do "
    "not add to the project-level total: some items carry cost but no budget line, and two workbooks "
    "hold months the item blocks do not cover. The reconciliation is in "
    "`data/processed/validation.json`."
))"""),
    md("""## 6. What this cannot tell you

- **Eight projects, one contractor, one region, 2011-2015.** Nothing here is an industry average, and
  the error statistics rest on 61 project-months, not thousands.
- **The portfolio finished under budget** (-6.2%), driven by two projects where scope was cut. That
  is why every rule over-forecasts on average: the rules assume the remaining work is still wanted.
- **No inflation adjustment.** Amounts are as recorded in the year they were spent.
- **No schedule risk model.** SPI is reported but the forecast is a cost forecast; a probabilistic
  finish date needs a duration model this dataset does not support.
- **EV is the workbook's own earned value**, computed by the contractor's quantity-based rules. It is
  taken as given, not rebuilt."""),
]

notebook = nbf.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3.10"},
})
TARGET.parent.mkdir(parents=True, exist_ok=True)
nbf.write(notebook, TARGET)
print(f"wrote {TARGET} ({len(cells)} cells)")
