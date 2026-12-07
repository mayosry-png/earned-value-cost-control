"""Turn the eight source workbooks into tidy earned-value tables.

Each workbook in the portfolio has a sheet called ``Portfolio WBS`` that holds, per
work-breakdown item: the budget at completion (BAC), the final quantity and final
cost, and then one five-column block per month reporting the planned quantity (PQ),
planned value (PV), actual quantity (AQ), actual cost (AC) and earned value (EV).

The blocks are cumulative: PV, AC and EV in month *t* are totals from the start of
the project, not that month's spend. At the foot of the sheet the workbook repeats
its own project totals for every month (PV, EV, AC). This module reads both and
checks one against the other, so a parsing mistake shows up as a mismatch instead of
a quiet wrong number.

Everything the pipeline publishes is derived from these workbooks. Nothing is
simulated, resampled or filled in.

Usage:  PYTHONPATH=src python -m evm.extract
"""
from __future__ import annotations

import datetime as dt
import json
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import openpyxl

warnings.filterwarnings("ignore", message="Print area cannot be set")

REPO = Path(__file__).resolve().parents[2]
RAW = REPO / "data" / "raw"
OUT = REPO / "data" / "processed"
SHEET = "Portfolio WBS"
EPOCH = dt.datetime(1899, 12, 30)  # Excel's day zero for serial dates

PROJECT_NAMES = {
    "P01": "Airport car park",
    "P02": "Landfill cell",
    "P03": "Regional bypass road",
    "P04": "Regional arterial pavement repairs",
    "P05": "Semi-urban road reconstruction",
    "P06": "Urban road reconstruction",
    "P17": "Marina subdivision",
    "P18": "Rural road repairs",
}

FILES = {
    "P01": "P018 - P01 Airport Carpark.xlsx",
    "P02": "P019 - P02 Landfill Cell.xlsx",
    "P03": "P020 - P03 Regional Bypass Road.xlsx",
    "P04": "P021 - P04 Regional Arterial Pavement Repairs.xlsx",
    "P05": "P022 - P05 Semi-Urban Road Reconstruction.xlsx",
    "P06": "P024 - P06 Urban Road Reconstruction.xlsx",
    "P17": "P038 - P17 Marina Sub-division.xlsx",
    "P18": "P039 - P18 Rural Road Repairs.xlsx",
}


def as_date(value) -> dt.date | None:
    """Read a date cell that may be a datetime, a date, or an Excel serial number."""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, (int, float)) and 20000 < float(value) < 60000:
        return (EPOCH + dt.timedelta(days=float(value))).date()
    return None


def as_float(value) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def month_start(day: dt.date) -> dt.date:
    return day.replace(day=1)


def add_months(day: dt.date, months: int) -> dt.date:
    month = day.month - 1 + months
    return dt.date(day.year + month // 12, month % 12 + 1, 1)


@dataclass
class WorkbookData:
    project_id: str
    project_name: str
    months: list[dt.date] = field(default_factory=list)
    project_series: dict[str, list[float]] = field(default_factory=lambda: {"pv": [], "ev": [], "ac": []})
    series_source: str = ""
    items: list[dict] = field(default_factory=list)
    item_series: list[dict] = field(default_factory=list)
    bac_total: float | None = None
    final_cost_total: float | None = None
    checks: dict = field(default_factory=dict)


def _label(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _find_column(header: Iterable, names: list[str]) -> int | None:
    cells = [_label(v).lower() for v in header]
    for name in names:
        for index, cell in enumerate(cells):
            if cell == name:
                return index
    return None


def parse_workbook(path: Path, project_id: str) -> WorkbookData:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[SHEET]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    width = max(len(r) for r in rows)
    rows = [r + [None] * (width - len(r)) for r in rows]

    # The metrics row is the one that repeats PQ/PV/AQ/AC/EV; the row above it carries
    # the month labels and the item-column headings.
    metrics_row = max(range(len(rows)), key=lambda i: sum(1 for c in rows[i] if _label(c) == "PV"))
    labels = [_label(c) for c in rows[metrics_row]]
    header = rows[metrics_row - 1]

    first_block = labels.index("PQ")
    blocks: list[tuple[int, dt.date | None]] = []
    index = first_block
    while index + 4 < width and labels[index:index + 5] == ["PQ", "PV", "AQ", "AC", "EV"]:
        date = next((as_date(header[index + k]) for k in range(5) if as_date(header[index + k])), None)
        blocks.append((index, date))
        index += 5

    # Author-written project totals at the foot of the sheet: a label row (PV, EV, AC)
    # followed by one row per month.
    bottom_labels_row = None
    for i, row in enumerate(rows):
        cells = [_label(c) for c in row]
        for j in range(len(cells) - 2):
            if cells[j:j + 3] == ["PV", "EV", "AC"]:
                bottom_labels_row = (i, j)
                break
        if bottom_labels_row:
            break

    bottom: list[tuple[dt.date, dict[str, float]]] = []
    if bottom_labels_row:
        row_index, column = bottom_labels_row
        for row in rows[row_index + 1:]:
            date = next((as_date(c) for c in row[:6] if as_date(c)), None)
            if date is None:
                continue
            pv, ev, ac = (as_float(row[column + k]) for k in range(3))
            if pv is None or ev is None or ac is None:
                continue
            bottom.append((month_start(date), {"pv": pv, "ev": ev, "ac": ac}))

    # Item-level rows, and the workbook's own BAC / final-cost totals row.
    bac_col = _find_column(header, ["bac", "budget"])
    final_cost_col = _find_column(header, ["final cost"])
    quantity_col = _find_column(header, ["quantity", "sq"])
    unit_col = _find_column(header, ["unit", "uom"])
    if bac_col is None or final_cost_col is None:
        raise ValueError(f"{path.name}: could not locate BAC / Final Cost columns")

    data = WorkbookData(project_id=project_id, project_name=PROJECT_NAMES.get(project_id, path.stem))
    totals_row = None
    for row in rows[metrics_row + 1:]:
        description = _label(row[1])
        if description.lower().startswith("total"):
            totals_row = row
            continue
        if not description or as_date(row[1]):
            continue
        bac = as_float(row[bac_col])
        final_cost = as_float(row[final_cost_col])
        if bac is None and final_cost is None:
            continue
        item = {
            "project_id": project_id,
            "wbs": _label(row[0]),
            "description": description,
            "unit": _label(row[unit_col]) if unit_col is not None else "",
            "quantity": as_float(row[quantity_col]) if quantity_col is not None else None,
            "bac": bac,
            "final_cost": final_cost,
        }
        data.items.append(item)
        for position, (start, date) in enumerate(blocks):
            if date is None:
                date = bottom[position][0] if position < len(bottom) else None
            if date is None:
                continue
            values = {}
            for offset, name in enumerate(["pq", "pv", "aq", "ac", "ev"]):
                values[name] = as_float(row[start + offset]) or 0.0
            data.item_series.append({
                "project_id": project_id,
                "wbs": item["wbs"],
                "description": description,
                "month": month_start(date),
                **{k: values[k] for k in ("pv", "ev", "ac")},
            })

    if totals_row is not None:
        data.bac_total = as_float(totals_row[bac_col])
        data.final_cost_total = as_float(totals_row[final_cost_col])

    if bottom:
        data.months = [d for d, _ in bottom]
        for key in ("pv", "ev", "ac"):
            data.project_series[key] = [v[key] for _, v in bottom]
        data.series_source = "workbook_totals"
    else:
        # Fall back to summing the item blocks when a workbook has no totals block.
        months: list[dt.date] = []
        for row in data.item_series:
            if row["month"] not in months:
                months.append(row["month"])
        months.sort()
        data.months = months
        for key in ("pv", "ev", "ac"):
            per_month = {m: 0.0 for m in months}
            for row in data.item_series:
                per_month[row["month"]] += row[key]
            data.project_series[key] = [per_month[m] for m in months]
        data.series_source = "item_sums"

    data.checks = check(data, bottom)
    return data


def check(data: WorkbookData, bottom: list[tuple[dt.date, dict[str, float]]]) -> dict:
    """Compare item-level sums with the workbook's own totals."""
    result: dict = {"series_source": data.series_source}
    bac_sum = sum(i["bac"] or 0.0 for i in data.items)
    final_sum = sum(i["final_cost"] or 0.0 for i in data.items)
    result["bac_items_sum"] = bac_sum
    result["bac_workbook_total"] = data.bac_total
    result["final_cost_items_sum"] = final_sum
    result["final_cost_workbook_total"] = data.final_cost_total
    if data.bac_total:
        result["bac_rel_diff"] = abs(bac_sum - data.bac_total) / data.bac_total
    if data.final_cost_total:
        result["final_cost_rel_diff"] = abs(final_sum - data.final_cost_total) / data.final_cost_total

    if bottom and data.item_series:
        months = [m for m, _ in bottom]
        worst = {"pv": 0.0, "ev": 0.0, "ac": 0.0}
        for position, month in enumerate(months):
            rows = [r for r in data.item_series if r["month"] == month]
            for key in ("pv", "ev", "ac"):
                item_sum = sum(r[key] for r in rows)
                total = bottom[position][1][key]
                scale = max(abs(total), 1.0)
                worst[key] = max(worst[key], abs(item_sum - total) / scale)
        result["item_vs_total_max_rel_diff"] = worst
    return result


def build_frames(datasets: list[WorkbookData]):
    import pandas as pd

    projects = []
    months_rows = []
    item_rows = []
    item_month_rows = []
    for data in datasets:
        bac = data.bac_total if data.bac_total else sum(i["bac"] or 0.0 for i in data.items)
        final_cost = data.final_cost_total or data.project_series["ac"][-1]
        projects.append({
            "project_id": data.project_id,
            "project_name": data.project_name,
            "bac": bac,
            "final_cost": final_cost,
            "first_month": data.months[0],
            "last_month": data.months[-1],
            "months_observed": len(data.months),
            "series_source": data.series_source,
        })
        for position, month in enumerate(data.months):
            months_rows.append({
                "project_id": data.project_id,
                "month": month,
                "pv": data.project_series["pv"][position],
                "ev": data.project_series["ev"][position],
                "ac": data.project_series["ac"][position],
                "bac": bac,
            })
        for item in data.items:
            item_rows.append({**item, "project_id": data.project_id})
        item_month_rows.extend(data.item_series)

    months = pd.DataFrame(months_rows).sort_values(["project_id", "month"]).reset_index(drop=True)
    items = pd.DataFrame(item_rows)
    item_months = pd.DataFrame(item_month_rows)
    projects_df = pd.DataFrame(projects)
    for frame in (months, items, item_months):
        if "month" in frame:
            frame["month"] = pd.to_datetime(frame["month"])
    projects_df["first_month"] = pd.to_datetime(projects_df["first_month"])
    projects_df["last_month"] = pd.to_datetime(projects_df["last_month"])
    return projects_df, months, items, item_months


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    datasets = []
    for project_id, filename in FILES.items():
        path = RAW / filename
        if not path.exists():
            raise SystemExit(f"missing {path} - run: python data/download_raw.py")
        datasets.append(parse_workbook(path, project_id))

    projects, months, items, item_months = build_frames(datasets)
    projects.to_csv(OUT / "projects.csv", index=False, date_format="%Y-%m-%d")
    months.to_csv(OUT / "project_months.csv", index=False, date_format="%Y-%m-%d")
    items.to_csv(OUT / "wbs_items.csv", index=False)
    item_months.to_csv(OUT / "wbs_months.csv", index=False, date_format="%Y-%m-%d")

    report = {d.project_id: d.checks for d in datasets}
    (OUT / "validation.json").write_text(json.dumps(report, indent=2))

    print(f"{'project':6} {'months':>6} {'BAC':>12} {'final cost':>12} {'CPI':>6} {'SPI':>6}  series")
    lookup = projects.set_index("project_id")
    for data in datasets:
        bac = lookup.loc[data.project_id, "bac"]
        ev, ac, pv = data.project_series["ev"][-1], data.project_series["ac"][-1], data.project_series["pv"][-1]
        print(f"{data.project_id:6} {len(data.months):6d} {bac:12,.0f} {ac:12,.0f} "
              f"{ev / ac if ac else float('nan'):6.3f} {ev / pv if pv else float('nan'):6.3f}  {data.series_source}")
    worst = max((c.get("item_vs_total_max_rel_diff", {}) or {}).get("pv", 0.0) for c in report.values())
    print(f"\nlargest item-sum vs workbook-total difference across all months: {worst:.2e}")
    print(f"written to {OUT}")


if __name__ == "__main__":
    main()
