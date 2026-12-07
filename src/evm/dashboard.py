"""Build the interactive dashboard: one self-contained HTML file.

Everything is pre-computed in Python and embedded as JSON, so the page needs no
server and no data files: open ``index.html`` and it works. Plotly itself is loaded
from a CDN, which is the only external request the page makes.

Usage:  PYTHONPATH=src python -m evm.dashboard
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd

from . import analyze as A
from . import forecast as F
from . import metrics as M

REPO = Path(__file__).resolve().parents[2]
OUTPUT = REPO / "index.html"

METHOD_LABELS = {
    "budget": "EAC = BAC (ignore performance)",
    "cpi": "EAC = BAC / CPI",
    "atypical": "EAC = AC + (BAC - EV)",
    "composite": "EAC = AC + (BAC - EV) / (CPI x SPI)",
    "weighted": "EAC = AC + (BAC - EV) / (0.8 CPI + 0.2 SPI)",
}


def _round(value, digits=0):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    return round(float(value), digits)


def build_payload(result) -> dict:
    data = M.load()
    months = M.with_metrics(data["months"])
    summary = result["summary"].set_index("project_id")

    projects = []
    series: dict[str, dict] = {}
    forecast_payload: dict[str, dict] = {}
    for project_id in sorted(months["project_id"].unique()):
        frame = months[months["project_id"] == project_id].sort_values("month")
        row = summary.loc[project_id]
        midpoint = frame.iloc[(frame["pct_complete"] - 0.5).abs().argsort()[:1]]
        projects.append({
            "id": project_id,
            "name": row["project_name"],
            "cpi_mid": _round(float(midpoint["cpi"].iloc[0]), 3),
            "mid_month": midpoint["month"].dt.strftime("%Y-%m").iloc[0],
            "pct_at_mid": _round(float(midpoint["pct_complete"].iloc[0]), 3),
            "bac": _round(row["bac"]),
            "final_cost": _round(row["final_ac"]),
            "cpi": _round(row["final_cpi"], 3),
            "spi": _round(row["final_spi"], 3),
            "overrun_pct": _round(row["overrun_pct"], 4),
            "months": int(len(frame)),
        })
        series[project_id] = {
            "month": frame["month"].dt.strftime("%Y-%m").tolist(),
            "pv": [_round(v) for v in frame["pv"]],
            "ev": [_round(v) for v in frame["ev"]],
            "ac": [_round(v) for v in frame["ac"]],
            "cpi": [_round(v, 3) for v in frame["cpi"]],
            "spi": [_round(v, 3) for v in frame["spi"]],
            "cv": [_round(v) for v in frame["cv"]],
            "sv": [_round(v) for v in frame["sv"]],
            "pct": [_round(v, 4) for v in frame["pct_complete"]],
        }
        paths = result["paths"][result["paths"]["project_id"] == project_id]
        if paths.empty:
            forecast_payload[project_id] = {"month": [], "progress": [], "by_method": {}}
        else:
            base = paths[paths["method"] == "atypical"].sort_values("month")
            by_method = {}
            for method in F.METHODS:
                block = paths[paths["method"] == method].sort_values("month")
                by_method[method] = {
                    "eac": [_round(v) for v in block["eac"]],
                    "p10": [_round(v) for v in block["p10"]],
                    "p90": [_round(v) for v in block["p90"]],
                    "prob_over_bac": [_round(v, 3) for v in block["prob_over_bac"]],
                }
            forecast_payload[project_id] = {
                "month": base["month"].dt.strftime("%Y-%m").tolist(),
                "progress": [_round(v, 4) for v in base["progress"]],
                "bucket": base["bucket"].astype(str).tolist(),
                "band_n": [int(v) for v in base["band_n"]],
                "final_cost": _round(base["final_cost"].iloc[0]),
                "bac": _round(base["bac"].iloc[0]) if "bac" in base else _round(summary.loc[project_id, "bac"]),
                "by_method": by_method,
            }

    portfolio = result["portfolio"]
    accuracy_rows = result["accuracy"].to_dict(orient="records")
    items = result["items"]
    item_rows = [
        {
            "project_id": r.project_id,
            "description": r.description,
            "bac": _round(r.bac),
            "final_cost": _round(r.final_cost),
            "variance": _round(r.variance),
            "variance_pct": _round(r.variance_pct, 4),
        }
        for r in items.itertuples()
    ]
    return {
        "generated": date.today().isoformat(),
        "headline": {k: (_round(v, 4) if isinstance(v, float) else v) for k, v in result["headline"].items()},
        "projects": projects,
        "portfolio": {
            "month": portfolio["month"].dt.strftime("%Y-%m").tolist(),
            "pv": [_round(v) for v in portfolio["pv"]],
            "ev": [_round(v) for v in portfolio["ev"]],
            "ac": [_round(v) for v in portfolio["ac"]],
            "pv_month": [_round(v) for v in portfolio["pv_month"]],
            "ac_month": [_round(v) for v in portfolio["ac_month"]],
            "cpi": [_round(v, 3) for v in portfolio["cpi"]],
            "spi": [_round(v, 3) for v in portfolio["spi"]],
            "projects_live": [int(v) for v in portfolio["projects_live"]],
        },
        "series": series,
        "forecast": forecast_payload,
        "accuracy": accuracy_rows,
        "items": item_rows,
        "compare": [
            {k: (_round(v, 4) if isinstance(v, float) else v) for k, v in c.items()}
            for c in result["compare"]
        ],
        "methods": METHOD_LABELS,
    }


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Earned value control on eight real construction projects</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>
<style>
  :root {
    --ink: #14212e; --muted: #5c6b7a; --line: #dfe5ec; --bg: #f6f8fa;
    --card: #ffffff; --ev: #1f6f8b; --ac: #c1553b; --pv: #8fa6bf; --accent: #b8860b;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--ink);
         font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
         line-height: 1.5; }
  header { background: #10202e; color: #fff; padding: 28px 32px 22px; }
  header h1 { margin: 0 0 6px; font-size: 24px; font-weight: 650; letter-spacing: -0.2px; }
  header p { margin: 0; color: #b9c7d4; font-size: 13.5px; max-width: 900px; }
  .stats { display: flex; flex-wrap: wrap; gap: 26px; margin-top: 18px; }
  .stat .v { font-size: 20px; font-weight: 650; }
  .stat .k { font-size: 11.5px; color: #9fb1c1; text-transform: uppercase; letter-spacing: .06em; }
  nav { display: flex; gap: 4px; padding: 0 32px; background: #fff; border-bottom: 1px solid var(--line);
        position: sticky; top: 0; z-index: 10; }
  nav button { background: none; border: 0; border-bottom: 2px solid transparent; padding: 13px 14px;
               font-size: 13.5px; color: var(--muted); cursor: pointer; font-family: inherit; }
  nav button.on { color: var(--ink); border-bottom-color: var(--ev); font-weight: 600; }
  main { padding: 24px 32px 60px; max-width: 1180px; margin: 0 auto; }
  section { display: none; }
  section.on { display: block; }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 16px 18px; margin-bottom: 18px; }
  .card h2 { margin: 0 0 4px; font-size: 15px; }
  .card p.note { margin: 0 0 10px; color: var(--muted); font-size: 12.5px; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
  @media (max-width: 900px) { .grid2 { grid-template-columns: 1fr; } }
  table { border-collapse: collapse; width: 100%; font-size: 12.5px; }
  th, td { text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--line); }
  th:first-child, td:first-child { text-align: left; }
  thead th { color: var(--muted); font-weight: 600; font-size: 11.5px; text-transform: uppercase; letter-spacing: .04em; }
  tr:hover td { background: #f9fbfc; }
  .pos { color: var(--ac); } .neg { color: var(--ev); }
  .controls { display: flex; gap: 14px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; font-size: 13px; }
  select, input[type=range] { font-family: inherit; font-size: 13px; }
  select { padding: 6px 8px; border: 1px solid var(--line); border-radius: 6px; background: #fff; }
  .pill { display: inline-block; padding: 2px 8px; border-radius: 999px; background: #eef3f7;
          color: var(--muted); font-size: 11.5px; }
  footer { padding: 0 32px 40px; max-width: 1180px; margin: 0 auto; color: var(--muted); font-size: 12px; }
  .kv { display: grid; grid-template-columns: 190px 1fr; gap: 6px 14px; font-size: 13px; }
  .kv dt { color: var(--muted); } .kv dd { margin: 0; }
  code { background: #eef3f7; padding: 1px 5px; border-radius: 4px; font-size: 12px; }
</style>
</head>
<body>
<header>
  <h1>Earned value control on eight real construction projects</h1>
  <p>Monthly planned value, earned value and actual cost from a contractor's own
  cost-control workbooks, plus a backtest of five standard estimate-at-completion rules
  against the cost each project actually finished at.</p>
  <div class="stats">__STATS__</div>
</header>
<nav>
  <button data-tab="overview" class="on">Portfolio</button>
  <button data-tab="project">Project detail</button>
  <button data-tab="accuracy">Forecast accuracy</button>
  <button data-tab="items">Work packages</button>
  <button data-tab="method">Data &amp; method</button>
</nav>
<main>
  <section id="overview" class="on">
    <div class="card">
      <h2>Portfolio curve</h2>
      <p class="note">Monthly increments summed across the projects that were live, then accumulated.
      The flat stretch in 2013-2014 is the gap between the 2011-12 portfolio and the two later projects.</p>
      <div id="portfolio-chart" style="height:430px"></div>
    </div>
    <div class="grid2">
      <div class="card">
        <h2>Where each project landed</h2>
        <p class="note">Early cost performance is the best single signal of the final outcome. Points on the dotted line would mean the half-way index was exactly right.</p>
        <div id="portfolio-scatter" style="height:360px"></div>
      </div>
      <div class="card">
        <h2>Projects</h2>
        <p class="note">Click a row to open it in the project view.</p>
        <div id="project-table"></div>
      </div>
    </div>
  </section>

  <section id="project">
    <div class="card">
      <div class="controls">
        <label>Project <select id="project-select"></select></label>
        <span class="pill" id="project-pill"></span>
      </div>
      <div id="project-chart" style="height:400px"></div>
    </div>
    <div class="grid2">
      <div class="card">
        <h2>Cost and schedule variance by month</h2>
        <p class="note">CV = EV - AC (below zero means spending faster than earning), SV = EV - PV.</p>
        <div id="variance-chart" style="height:330px"></div>
      </div>
      <div class="card">
        <h2>Performance indices</h2>
        <p class="note">SPI returns to 1.00 in the final month by construction, because the plan is finished.</p>
        <div id="index-chart" style="height:330px"></div>
      </div>
    </div>
    <div class="card">
      <h2>Final-cost forecast as it stood each month</h2>
      <p class="note">Band is the 80% predictive interval built from that rule's own errors in the same progress band.
      In a project's final month the forecast equals the actual cost, so the band closes by construction.</p>
      <div class="controls">
        <label>Rule <select id="method-select"></select></label>
        <label>As of <input type="range" id="month-slider" min="0" max="1" value="0" style="width:220px">
          <span id="month-label" class="pill"></span></label>
      </div>
      <div id="forecast-chart" style="height:400px"></div>
      <div id="forecast-table" style="margin-top:12px"></div>
    </div>
  </section>

  <section id="accuracy">
    <div class="card">
      <h2>How wrong each rule was</h2>
      <p class="note">Every rule is scored at every month of every project where at least 5% of the budget
      had been earned, excluding each project's final month (where EV equals BAC and every rule is exact).
      Error is against the cost the project actually finished at.</p>
      <div id="accuracy-chart" style="height:380px"></div>
    </div>
    <div class="grid2">
      <div class="card">
        <h2>Error by stage</h2>
        <div id="accuracy-heat" style="height:360px"></div>
      </div>
      <div class="card">
        <h2>Paired comparison</h2>
        <p class="note">Same project-months, two rules, bootstrap on the difference in absolute error.</p>
        <div id="compare-table"></div>
      </div>
    </div>
  </section>

  <section id="items">
    <div class="card">
      <div class="controls">
        <label>Project <select id="items-select"></select></label>
        <label>Show <select id="items-count">
          <option value="12">top 12</option><option value="20">top 20</option><option value="40">top 40</option>
        </select></label>
      </div>
      <h2>Work packages furthest from budget</h2>
      <p class="note">Final cost minus budget for each work-breakdown item. Quantity changes, not just rate
      changes, move these numbers: a package that was cut back shows as a large negative variance.</p>
      <div id="items-chart" style="height:520px"></div>
      <div id="items-table" style="margin-top:14px"></div>
    </div>
  </section>

  <section id="method">
    <div class="card">
      <h2>What this page is</h2>
      <dl class="kv">
        <dt>Data</dt><dd>Eight completed civil construction projects from a Queensland contractor's portfolio,
        published by Thiele, Ryan and Abbasi (2020) on figshare under CC BY 4.0,
        DOI <code>10.6084/m9.figshare.12998822</code>. Described in <em>Data in Brief</em> 34:106659.</dd>
        <dt>Extracted from</dt><dd>The <code>Portfolio WBS</code> sheet of each project workbook: per work-breakdown
        item, the budget at completion, the final cost, and one block of planned quantity, PV, AQ, AC and EV per month.</dd>
        <dt>Currency</dt><dd>Australian dollars, as recorded by the contractor. Not inflated to a common year.</dd>
        <dt>Checks</dt><dd>Item-level sums are compared with the workbook's own monthly totals; they agree exactly
        in six of eight workbooks and within 0.4% in the other two, where the workbook holds months the item
        blocks do not cover.</dd>
        <dt>Forecast rules</dt><dd>Five standard earned-value formulas, scored against the true final cost.</dd>
        <dt>Uncertainty</dt><dd>Bootstrap predictive interval from each rule's own historical errors in the same
        progress band. It is an empirical statement about these eight projects, not a model of the future.</dd>
        <dt>What is not here</dt><dd>No simulated data, no filled gaps, no inflation adjustment, no claim that the
        eight projects represent the industry.</dd>
      </dl>
    </div>
  </section>
</main>
<footer>
  <p>Data: Thiele, B., Ryan, M., Abbasi, A. (2020), <em>Project Portfolio Dataset</em>, figshare,
  DOI 10.6084/m9.figshare.12998822, CC BY 4.0. Analysis and page built from the same scripts that produce the
  repository's figures and README numbers.</p>
</footer>
<script>
const DATA = __DATA__;
const C = {pv: '#8fa6bf', ev: '#1f6f8b', ac: '#c1553b', accent: '#b8860b', ink: '#14212e', line: '#dfe5ec'};
const money = v => v === null || v === undefined ? '' : (v / 1e6).toFixed(2) + 'M';
const fmt = v => v === null || v === undefined ? '' : v.toLocaleString(undefined, {maximumFractionDigits: 0});
const pct = v => v === null || v === undefined ? '' : (v * 100).toFixed(1) + '%';
const baseLayout = (title) => ({
  title: {text: title, font: {size: 13}},
  margin: {l: 58, r: 18, t: 34, b: 40},
  font: {family: 'inherit', size: 11, color: C.ink},
  paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
  xaxis: {gridcolor: C.line, zeroline: false},
  yaxis: {gridcolor: C.line, zeroline: false},
  legend: {orientation: 'h', y: -0.18, x: 0}
});
const config = {displayModeBar: false, responsive: true};

function renderPortfolio() {
  const p = DATA.portfolio;
  const mm = arr => arr.map(v => v / 1e6);
  const traces = [
    {x: p.month, y: mm(p.pv), name: 'Planned value', type: 'scatter', mode: 'lines', line: {color: C.pv, width: 2.4},
     hovertemplate: 'PV %{y:.2f}M<extra></extra>'},
    {x: p.month, y: mm(p.ev), name: 'Earned value', type: 'scatter', mode: 'lines', line: {color: C.ev, width: 2.4},
     hovertemplate: 'EV %{y:.2f}M<extra></extra>'},
    {x: p.month, y: mm(p.ac), name: 'Actual cost', type: 'scatter', mode: 'lines', line: {color: C.ac, width: 2.4},
     hovertemplate: 'AC %{y:.2f}M<extra></extra>'},
    {x: p.month, y: mm(p.ac_month), name: 'Actual per month', type: 'bar', yaxis: 'y2',
     marker: {color: 'rgba(193,85,59,0.35)'}, hovertemplate: '%{y:.2f}M per month<extra></extra>'}
  ];
  const layout = baseLayout('');
  layout.yaxis.title = {text: 'AUD, millions cumulative'};
  layout.yaxis2 = {overlaying: 'y', side: 'right', showgrid: false, title: {text: 'per month', standoff: 12}};
  layout.hovermode = 'x unified';
  Plotly.newPlot('portfolio-chart', traces, layout, config);
}

function renderScatter() {
  const rows = DATA.projects;
  const trace = {
    x: rows.map(r => r.cpi_mid), y: rows.map(r => r.cpi),
    text: rows.map(r => r.id),
    customdata: rows.map(r => [r.name, r.mid_month, r.pct_at_mid, r.bac / 1e6, r.final_cost / 1e6]),
    mode: 'markers+text', type: 'scatter',
    textposition: 'bottom center', textfont: {size: 10},
    marker: {size: 11, color: C.ev, line: {color: '#fff', width: 1}},
    hovertemplate: '%{text} %{customdata[0]}<br>CPI at %{customdata[1]} (%{customdata[2]:.0%} complete): %{x:.3f}' +
                   '<br>CPI at completion: %{y:.3f}<br>budget %{customdata[3]:.2f}M, final %{customdata[4]:.2f}M<extra></extra>'
  };
  const lo = Math.min(...rows.map(r => Math.min(r.cpi_mid, r.cpi))) - 0.04;
  const hi = Math.max(...rows.map(r => Math.max(r.cpi_mid, r.cpi))) + 0.04;
  const layout = baseLayout('Cost performance at half-way against cost performance at the end');
  layout.xaxis = {title: {text: 'CPI closest to 50% complete'}, gridcolor: C.line, range: [lo, hi]};
  layout.yaxis = {title: {text: 'CPI at completion'}, gridcolor: C.line, range: [lo, hi]};
  layout.shapes = [{type: 'line', x0: lo, x1: hi, y0: lo, y1: hi, line: {color: C.line, dash: 'dot'}}];
  Plotly.newPlot('portfolio-scatter', [trace], layout, config);
}

function renderProjectTable() {
  const rows = DATA.projects.slice().sort((a, b) => a.overrun_pct - b.overrun_pct);
  let html = '<table><thead><tr><th>Project</th><th>Budget</th><th>Final cost</th><th>Variance</th>' +
             '<th>CPI</th><th>SPI</th><th>Months</th></tr></thead><tbody>';
  for (const r of rows) {
    html += '<tr style="cursor:pointer" onclick="openProject(\\'' + r.id + '\\')">' +
      '<td>' + r.id + ' &nbsp;' + r.name + '</td>' +
      '<td>' + fmt(r.bac) + '</td><td>' + fmt(r.final_cost) + '</td>' +
      '<td class="' + (r.overrun_pct > 0 ? 'pos' : 'neg') + '">' + pct(r.overrun_pct) + '</td>' +
      '<td>' + r.cpi.toFixed(3) + '</td><td>' + r.spi.toFixed(3) + '</td><td>' + r.months + '</td></tr>';
  }
  html += '</tbody></table>';
  document.getElementById('project-table').innerHTML = html;
}

let current = null, method = 'atypical';

function openProject(id) {
  current = id;
  document.getElementById('project-select').value = id;
  showTab('project');
  renderProject(id);
}

function renderProject(id) {
  const s = DATA.series[id];
  const meta = DATA.projects.find(p => p.id === id);
  document.getElementById('project-pill').textContent =
    'budget ' + money(meta.bac) + ' | final ' + money(meta.final_cost) + ' | ' + pct(meta.overrun_pct) + ' against budget';

  const mm = arr => arr.map(v => v / 1e6);
  Plotly.newPlot('project-chart', [
    {x: s.month, y: mm(s.pv), name: 'Planned value', type: 'scatter', mode: 'lines', line: {color: C.pv, width: 2.4}},
    {x: s.month, y: mm(s.ev), name: 'Earned value', type: 'scatter', mode: 'lines', line: {color: C.ev, width: 2.4}},
    {x: s.month, y: mm(s.ac), name: 'Actual cost', type: 'scatter', mode: 'lines', line: {color: C.ac, width: 2.4}},
    {x: s.month, y: s.ev.map(() => meta.bac / 1e6), name: 'Budget', type: 'scatter', mode: 'lines',
     line: {color: C.ink, width: 1, dash: 'dot'}}
  ], Object.assign(baseLayout(id + ' - ' + meta.name), {
    yaxis: {title: {text: 'AUD, millions cumulative'}, gridcolor: C.line},
    hovermode: 'x unified'
  }), config);

  Plotly.newPlot('variance-chart', [
    {x: s.month, y: s.cv.map(v => v / 1e6), name: 'Cost variance', type: 'bar',
     marker: {color: s.cv.map(v => v >= 0 ? C.ev : C.ac)}},
    {x: s.month, y: s.sv.map(v => v / 1e6), name: 'Schedule variance', type: 'bar',
     marker: {color: 'rgba(143,166,191,0.85)'}}
  ], Object.assign(baseLayout(''), {barmode: 'group',
    yaxis: {title: {text: 'AUD, millions'}, gridcolor: C.line}}), config);

  Plotly.newPlot('index-chart', [
    {x: s.month, y: s.cpi, name: 'CPI', type: 'scatter', mode: 'lines+markers', line: {color: C.ev, width: 2}},
    {x: s.month, y: s.spi, name: 'SPI', type: 'scatter', mode: 'lines+markers', line: {color: C.accent, width: 2}}
  ], Object.assign(baseLayout(''), {
    yaxis: {title: {text: 'index'}, gridcolor: C.line},
    shapes: [{type: 'line', x0: s.month[0], x1: s.month[s.month.length - 1], y0: 1, y1: 1,
              line: {color: C.ink, width: 1, dash: 'dot'}}]
  }), config);

  const slider = document.getElementById('month-slider');
  const progress = DATA.forecast[id].progress;
  slider.max = Math.max(0, DATA.forecast[id].month.length - 1);
  // start at the month closest to half-way: the end of a project is not a forecast
  let start = 0;
  if (progress.length) {
    start = progress.reduce((best, value, index) =>
      Math.abs(value - 0.5) < Math.abs(progress[best] - 0.5) ? index : best, 0);
  }
  slider.value = start;
  renderForecast(id, method, Number(slider.value));
}

function renderForecast(id, method, index) {
  const f = DATA.forecast[id];
  const m = f.by_method[method];
  if (!m || !m.eac.length) { document.getElementById('forecast-chart').innerHTML = '<p class="note">Not enough earned progress in this project to score a forecast.</p>'; return; }
  const idx = Math.min(index, m.eac.length - 1);
  document.getElementById('month-label').textContent = f.month[idx] + ' | ' + pct(f.progress[idx]) + ' complete | ' + f.bucket[idx];

  const traces = [
    {x: f.month, y: m.p90.map(v => v / 1e6), name: 'P90', type: 'scatter', mode: 'lines', line: {width: 0}, showlegend: false},
    {x: f.month, y: m.p10.map(v => v / 1e6), name: '80% band', type: 'scatter', mode: 'lines', line: {width: 0},
     fill: 'tonexty', fillcolor: 'rgba(31,111,139,0.15)'},
    {x: f.month, y: m.eac.map(v => v / 1e6), name: DATA.methods[method], type: 'scatter', mode: 'lines+markers',
     line: {color: C.ev, width: 2.4}},
    {x: f.month, y: f.month.map(() => f.final_cost / 1e6), name: 'actual final cost', type: 'scatter',
     mode: 'lines', line: {color: C.ac, width: 2}},
    {x: f.month, y: f.month.map(() => f.bac / 1e6), name: 'budget at completion', type: 'scatter',
     mode: 'lines', line: {color: C.ink, width: 1, dash: 'dot'}}
  ];
  const layout = Object.assign(baseLayout(''), {
    yaxis: {title: {text: 'AUD, millions'}, gridcolor: C.line},
    shapes: [{type: 'line', x0: f.month[idx], x1: f.month[idx], y0: 0, y1: 1, yref: 'paper',
              line: {color: C.accent, width: 1.5, dash: 'dash'}}],
    hovermode: 'x unified'
  });
  Plotly.newPlot('forecast-chart', traces, layout, config);

  let html = '<table><thead><tr><th>Rule at ' + f.month[idx] + '</th><th>EAC</th><th>P10</th><th>P90</th>' +
             '<th>vs final</th><th>P(over budget)</th></tr></thead><tbody>';
  for (const key of Object.keys(DATA.methods)) {
    const block = f.by_method[key];
    if (!block || !block.eac.length) continue;
    const eac = block.eac[idx], p10 = block.p10[idx], p90 = block.p90[idx];
    const err = eac === null ? null : (eac - f.final_cost) / f.final_cost;
    html += '<tr><td>' + DATA.methods[key] + (key === method ? ' <span class="pill">shown</span>' : '') + '</td>' +
      '<td>' + fmt(eac) + '</td><td>' + fmt(p10) + '</td><td>' + fmt(p90) + '</td>' +
      '<td class="' + (err > 0 ? 'pos' : 'neg') + '">' + (err === null ? '' : (err * 100).toFixed(1) + '%') + '</td>' +
      '<td>' + (block.prob_over_bac[idx] === null ? '' : pct(block.prob_over_bac[idx])) + '</td></tr>';
  }
  html += '</tbody></table>';
  document.getElementById('forecast-table').innerHTML = html;
}

function renderAccuracy() {
  const overall = DATA.accuracy.filter(r => r.bucket === 'all months')
    .sort((a, b) => a.mape - b.mape);
  Plotly.newPlot('accuracy-chart', [{
    x: overall.map(r => r.mape * 100), y: overall.map(r => r.method), type: 'bar', orientation: 'h',
    marker: {color: overall.map(r => r.method === 'atypical' ? C.ev : C.pv)},
    text: overall.map(r => (r.mape * 100).toFixed(1) + '%  (n=' + r.n + ')'), textposition: 'outside',
    hovertemplate: '%{y}: MAPE %{x:.2f}%<extra></extra>'
  }], Object.assign(baseLayout('Mean absolute percentage error, all scored months'), {
    xaxis: {title: {text: 'MAPE, %'}, gridcolor: C.line}, yaxis: {automargin: true},
    margin: {l: 110, r: 90, t: 34, b: 40}
  }), config);

  const bands = ['under 35% complete', '35-55% complete', '55-75% complete', '75%+ complete'];
  const methods = ['atypical', 'budget', 'cpi', 'weighted', 'composite'];
  const z = methods.map(mt => bands.map(b => {
    const row = DATA.accuracy.find(r => r.method === mt && r.bucket === b);
    return row ? +(row.mape * 100).toFixed(1) : null;
  }));
  Plotly.newPlot('accuracy-heat', [{
    z: z, x: ['<35%', '35-55%', '55-75%', '75%+'], y: methods, type: 'heatmap',
    colorscale: [[0, '#eef4f7'], [1, C.ac]], text: z.map(row => row.map(v => v + '%')),
    texttemplate: '%{text}', showscale: false, hovertemplate: '%{y} at %{x}: %{z}%<extra></extra>'
  }], Object.assign(baseLayout('MAPE by rule and stage of project'), {
    xaxis: {title: {text: 'earned progress when forecast was made'}}, yaxis: {automargin: true}
  }), config);

  let html = '<table><thead><tr><th>Comparison</th><th>Pairs</th><th>A</th><th>B</th><th>Difference</th>' +
             '<th>95% interval</th><th>P(A better)</th></tr></thead><tbody>';
  for (const c of DATA.compare) {
    html += '<tr><td>' + c.a + ' vs ' + c.b + '</td><td>' + c.n_pairs + '</td>' +
      '<td>' + (c.mean_abs_error_a * 100).toFixed(1) + '%</td><td>' + (c.mean_abs_error_b * 100).toFixed(1) + '%</td>' +
      '<td>' + (c.mean_difference * 100).toFixed(1) + ' pp</td>' +
      '<td>[' + (c.ci_low * 100).toFixed(1) + ', ' + (c.ci_high * 100).toFixed(1) + ']</td>' +
      '<td>' + (c.prob_a_better * 100).toFixed(1) + '%</td></tr>';
  }
  html += '</tbody></table><p class="note" style="margin-top:10px">Mean absolute percentage error of the two rules on the same ' +
          'project-months. An interval entirely below zero means the first rule was better on this sample.</p>';
  document.getElementById('compare-table').innerHTML = html;
}

function renderItems(projectId, count) {
  let rows = DATA.items.filter(r => r.bac > 0 && r.variance !== null);
  if (projectId !== 'all') rows = rows.filter(r => r.project_id === projectId);
  rows.sort((a, b) => Math.abs(b.variance) - Math.abs(a.variance));
  const top = rows.slice(0, count).sort((a, b) => a.variance - b.variance);
  Plotly.newPlot('items-chart', [{
    x: top.map(r => r.variance), y: top.map(r => r.project_id + '  ' + r.description), type: 'bar', orientation: 'h',
    marker: {color: top.map(r => r.variance > 0 ? C.ac : C.ev)},
    hovertemplate: '%{y}<br>variance %{x:,.0f} AUD<extra></extra>'
  }], Object.assign(baseLayout(''), {
    xaxis: {title: {text: 'final cost minus budget, AUD'}, gridcolor: C.line, tickformat: '.2s'},
    yaxis: {automargin: true, tickfont: {size: 10}},
    margin: {l: 260, r: 20, t: 10, b: 40}
  }), config);

  let html = '<table><thead><tr><th>Project</th><th>Work package</th><th>Budget</th><th>Final cost</th>' +
             '<th>Variance</th><th>%</th></tr></thead><tbody>';
  for (const r of top.slice().reverse()) {
    html += '<tr><td>' + r.project_id + '</td><td>' + r.description + '</td>' +
      '<td>' + fmt(r.bac) + '</td><td>' + fmt(r.final_cost) + '</td>' +
      '<td class="' + (r.variance > 0 ? 'pos' : 'neg') + '">' + fmt(r.variance) + '</td>' +
      '<td>' + pct(r.variance_pct) + '</td></tr>';
  }
  html += '</tbody></table>';
  document.getElementById('items-table').innerHTML = html;
}

function showTab(name) {
  document.querySelectorAll('section').forEach(s => s.classList.toggle('on', s.id === name));
  document.querySelectorAll('nav button').forEach(b => b.classList.toggle('on', b.dataset.tab === name));
  if (location.hash !== '#' + name) history.replaceState(null, '', '#' + name);
}

document.querySelectorAll('nav button').forEach(button => {
  button.addEventListener('click', () => showTab(button.dataset.tab));
});

function applyHash() {
  const name = (location.hash || '#overview').slice(1);
  if (['overview', 'project', 'accuracy', 'items', 'method'].includes(name)) showTab(name);
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', applyHash);

const projectSelect = document.getElementById('project-select');
DATA.projects.forEach(p => {
  const option = document.createElement('option');
  option.value = p.id; option.textContent = p.id + ' - ' + p.name;
  projectSelect.appendChild(option);
});
projectSelect.addEventListener('change', e => renderProject(e.target.value));

const methodSelect = document.getElementById('method-select');
Object.keys(DATA.methods).forEach(key => {
  const option = document.createElement('option');
  option.value = key; option.textContent = DATA.methods[key];
  if (key === 'atypical') option.selected = true;
  methodSelect.appendChild(option);
});
methodSelect.addEventListener('change', e => {
  method = e.target.value;
  renderForecast(current, method, Number(document.getElementById('month-slider').value));
});
document.getElementById('month-slider').addEventListener('input', e => {
  renderForecast(current, method, Number(e.target.value));
});

const itemsSelect = document.getElementById('items-select');
const allOption = document.createElement('option');
allOption.value = 'all'; allOption.textContent = 'all projects';
itemsSelect.appendChild(allOption);
DATA.projects.forEach(p => {
  const option = document.createElement('option');
  option.value = p.id; option.textContent = p.id + ' - ' + p.name;
  itemsSelect.appendChild(option);
});
const redrawItems = () => renderItems(itemsSelect.value, Number(document.getElementById('items-count').value));
itemsSelect.addEventListener('change', redrawItems);
document.getElementById('items-count').addEventListener('change', redrawItems);

renderPortfolio();
renderScatter();
renderProjectTable();
renderAccuracy();
renderItems('all', 12);
applyHash();
current = DATA.projects[0].id;
projectSelect.value = current;
renderProject(current);
</script>
</body>
</html>
"""


def build(result=None, output: Path | str = OUTPUT) -> Path:
    result = result or A.run()
    payload = build_payload(result)
    head = payload["headline"]
    stats = [
        ("projects", f"{head['projects']} completed projects"),
        ("budget", f"{head['bac_total'] / 1e6:,.2f}M AUD budget"),
        ("final cost", f"{head['final_cost_total'] / 1e6:,.2f}M AUD final cost"),
        ("against budget", f"{head['overrun_pct']:+.1%}"),
        ("over budget", f"{head['projects_over_budget']} of {head['projects']}"),
        ("best rule error", f"{head['best_rule_mape']:.1%}"),
    ]
    stats_html = "".join(
        f'<div class="stat"><div class="v">{value}</div><div class="k">{label}</div></div>'
        for label, value in stats
    )
    html = PAGE.replace("__DATA__", json.dumps(payload, separators=(",", ":"))).replace("__STATS__", stats_html)
    output = Path(output)
    output.write_text(html, encoding="utf-8")
    return output


if __name__ == "__main__":
    path = build()
    print(f"wrote {path} ({path.stat().st_size / 1024:,.0f} KB)")
