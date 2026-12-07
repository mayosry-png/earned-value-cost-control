# Cost control on eight real construction projects

**The data in this repository are real and published, not simulated.** Every planned value, earned
value and actual cost comes from a contractor's own monthly cost reports for eight completed civil
construction projects, released as open data by Thiele, Ryan and Abbasi (2020) on figshare under
CC BY 4.0 (DOI [10.6084/m9.figshare.12998822](https://doi.org/10.6084/m9.figshare.12998822),
described in *Data in Brief* 34:106659). No figures are generated, filled in or adjusted.

Across the eight projects the budget totalled **14.12M AUD** and the work
finished at **13.24M AUD**, 6.2% below budget.
**2 of 8** projects came in above budget, and both did so
narrowly (+1.5% was the worst); the largest saving was
27.2% on a project whose scope was cut back.

The forecasting result is the part worth arguing about. Five standard estimate-at-completion rules were
scored against the cost each project actually finished at, on 61 project-months.
The textbook composite rule (`AC + (BAC - EV) / (CPI x SPI)`) was the **worst**, with a mean absolute
error of 17.4%. The simplest rule, `EAC = AC + (BAC - EV)`, was the **best** at
5.7%. At half-way through a project the honest 80% band around that rule's forecast is
about **12% wide**.

---

## The decision this supports

A cost controller has spent money, earned some value against a baseline, and has to say what the job
will finally cost. Every month that number goes to a director who has to decide whether to release
more budget, re-sequence work, or escalate a claim. The number is always a forecast, and the useful
question is not "what is the EAC" but "how wrong is this forecast likely to be, and which of the
standard rules is least wrong on work like ours".

That question can be answered honestly here because the projects are finished: the truth is in the
data. A forecast rule can therefore be run on month 4 of a project and checked against month 14's
actual cost, which is what this repository does.

## Data

**Source.** Thiele, B., Ryan, M., Abbasi, A. (2020). *Project Portfolio Dataset*.
figshare. DOI [10.6084/m9.figshare.12998822](https://doi.org/10.6084/m9.figshare.12998822), version 3,
licensed CC BY 4.0. The companion paper is *Data in Brief* 34:106659,
DOI [10.1016/j.dib.2020.106659](https://doi.org/10.1016/j.dib.2020.106659).

**What it is.** A Queensland civil contractor's portfolio of completed local-government projects,
2011-2015, each between 0.81M and 3.19M AUD in budget, with
4 to 15 monthly cost reports. Each workbook holds the bottom-up budget, the time-phased actual
costs (12,139 individual cost records across the original six projects, per the paper) and, on the
`Portfolio WBS` sheet, one block per month of planned quantity, planned value, actual quantity, actual
cost and earned value per work-breakdown item.

**What was extracted.** `data/processed/project_months.csv` holds the monthly PV/EV/AC for each
project; `wbs_items.csv` and `wbs_months.csv` hold the work-package detail. The extractor reads the
workbook's own project totals and the item-level blocks separately and compares them: item sums
reproduce the workbook totals exactly in 6 of 8 workbooks, and within 0.4% in the other
two, where the workbook reports months that the item blocks do not cover. The comparison is written to
`data/processed/validation.json` and asserted in the tests.

**Currency.** Australian dollars as recorded in the year spent. No inflation adjustment, so a dollar
in 2011 and a dollar in 2015 are treated the same.

**Known quirks, stated rather than smoothed away.**
- P04 has a ten-month gap between its last progress month (November 2011) and the month the final cost
  was posted (September 2012). The final cost includes that late posting.
- P05's earned value dips in one month, a restatement in the source workbook; monthly increments are
  clamped at zero for the monthly views only.
- Two workbooks (P05, P17) report months in their totals block that the per-item blocks do not cover,
  so item-level detail there stops earlier than the project series.
- Earned value is the workbook's own quantity-based figure. It is taken as given, not rebuilt.

## Method

1. **Extract** (`src/evm/extract.py`). Read `Portfolio WBS` from each of the eight workbooks, find the
   metrics row, the month blocks and the author's totals block, and write tidy tables.
2. **Measure** (`src/evm/metrics.py`). CPI = EV/AC, SPI = EV/PV, CV = EV-AC, SV = EV-PV, percent
   complete = EV/BAC, all on the cumulative figures the workbook reports.
3. **Forecast** (`src/evm/forecast.py`). Five rules, each applied at every observed month:

| rule | formula | what it assumes |
|---|---|---|
| `budget` | EAC = BAC | performance so far tells you nothing |
| `cpi` | EAC = BAC / CPI | cost performance persists to the end |
| `atypical` | EAC = AC + (BAC - EV) | the variance so far never repeats |
| `composite` | EAC = AC + (BAC - EV) / (CPI x SPI) | cost and schedule performance both persist |
| `weighted` | EAC = AC + (BAC - EV) / (0.8 CPI + 0.2 SPI) | cost performance dominates, schedule still counts |

4. **Score** (`src/evm/forecast.py`). Each rule's forecast is compared with the project's true final
   cost. A month is scored once at least 5% of the budget has been earned and some cost is booked.
   Each project's final month is excluded, because there EV equals BAC and every rule returns the
   actual cost: scoring it would only flatter the rules.
5. **State the uncertainty** (`src/evm/forecast.py`). For each rule and each stage of a project
   (under 35%, 35-55%, 55-75%, 75%+ complete) the rule's log errors are resampled and combined with the
   uncertainty in their mean and spread, giving a predictive interval for a *single* project's final
   cost. It is an empirical statement about these eight projects, not a model of the future.

Everything runs from one entry point, `python -m evm.analyze`, which writes the tables in `reports/`
that the README, the notebook and the dashboard all read.

## Results

### Where each project landed

| Project | What it was | Budget (AUD) | Final cost (AUD) | Against budget | Final CPI | Months |
|---|---|---:|---:|---:|---:|---:|
| P01 | Airport car park | 1,953,141 | 1,982,829 | +1.5% | 0.985 | 8 |
| P04 | Regional arterial pavement repairs | 806,369 | 814,589 | +1.0% | 0.990 | 8 |
| P03 | Regional bypass road | 1,433,245 | 1,429,263 | -0.3% | 1.003 | 9 |
| P06 | Urban road reconstruction | 3,194,692 | 3,156,786 | -1.2% | 1.012 | 14 |
| P17 | Marina subdivision | 2,108,484 | 2,045,984 | -3.0% | 1.031 | 14 |
| P02 | Landfill cell | 1,161,213 | 1,084,980 | -6.6% | 1.070 | 4 |
| P05 | Semi-urban road reconstruction | 1,122,698 | 1,021,520 | -9.0% | 1.099 | 15 |
| P18 | Rural road repairs | 2,344,789 | 1,706,248 | -27.2% | 1.374 | 7 |

![Final cost against budget](reports/figures/03_final_vs_budget.svg)

The portfolio curve is built from monthly increments summed across the projects that were live, then
accumulated; summing each project's cumulative figures would saw-tooth as projects finished.

![Portfolio earned value curve](reports/figures/01_portfolio_scurve.svg)

CPI and SPI month by month. SPI returns to 1.00 in each project's last month by construction, because
the plan is finished; the path is the information.

![Cost and schedule indices](reports/figures/02_project_indices.svg)

Early cost performance is the best single signal of the outcome: the CPI closest to half-way through
each project correlates with its final CPI at r = 0.87 (n = 8), with a mean absolute gap of 0.067. With
eight projects that is suggestive, not conclusive.

### How wrong the forecast rules were

| Rule | Formula | Scored months | MAPE | Mean bias | 90th pct abs error |
|---|---|---:|---:|---:|---:|
| `atypical` | EAC = AC + (BAC - EV) | 61 | 5.7% | +3.8% | 13.1% |
| `budget` | EAC = BAC | 61 | 6.7% | +6.2% | 9.9% |
| `cpi` | EAC = BAC / CPI | 61 | 7.4% | +3.0% | 20.3% |
| `weighted` | EAC = AC + (BAC - EV) / (0.8 CPI + 0.2 SPI) | 61 | 7.6% | +4.9% | 17.2% |
| `composite` | EAC = AC + (BAC - EV) / (CPI x SPI) | 61 | 17.4% | +15.4% | 36.6% |

`MAPE` is the mean absolute percentage error against the true final cost; `mean bias` is the average
signed error, so a positive number means the rule forecast high.

![Forecast accuracy](reports/figures/04_eac_accuracy.svg)

By stage of the project, mean absolute percentage error:

| Rule | <35% complete | 35-55% | 55-75% | 75%+ |
|---|---|---|---|---|
| `atypical` | 4.1% | 3.7% | 11.1% | 4.8% |
| `budget` | 4.4% | 3.0% | 11.0% | 7.7% |
| `cpi` | 8.2% | 5.9% | 12.4% | 4.8% |
| `weighted` | 8.7% | 6.1% | 12.2% | 4.9% |
| `composite` | 33.4% | 16.2% | 17.9% | 5.4% |

The 55-75% band is the worst for every rule, and two projects supply most of it. P05's earned value
stalled for four months while costs kept arriving, so each rule read a temporary slowdown as a
permanent one and forecast about 24% high; the job then finished 9% under budget. P18 had its scope cut
back, which no cost-based rule can see coming. Errors made at that stage are expensive because there is
less time left to react to them.

### Is the ranking real, or noise from eight projects?

Each rule is compared with the leader on the same project-months, bootstrapping the difference in
absolute error:

| Comparison | Pairs | A MAPE | B MAPE | Difference | 95% interval | P(A better) |
|---|---:|---:|---:|---:|---|---:|
| `atypical` vs `cpi` | 61 | 5.7% | 7.4% | -1.7 pp | [-3.4, -0.4] pp | 99.5% |
| `atypical` vs `composite` | 61 | 5.7% | 17.4% | -11.7 pp | [-16.8, -7.3] pp | 100.0% |

The simpler rule beats both. Against the composite rule the gap is wide and the interval is far from
zero. Against `BAC / CPI` the gap is about one and a half percentage points and the interval stops
just short of zero, so a different eight projects could reverse it. The honest reading is: on this
portfolio, a simple rule that trusts the actual cost and the remaining budget was enough, and adding
schedule performance made forecasts worse, not better.

### The width of the forecast

At half-way through a project the 80% band around the best rule spans roughly
12% of the central estimate. For a 3M AUD job that is about
183k AUD either side of the central figure:
wide enough that a single number presented without it would be misleading.

![Forecast band for one project](reports/figures/05_forecast_band.svg)

### Where the money actually moved

Project-level CPI says a job is in trouble; work-package variances say where. The six largest movers:

| Project | Work package | Budget (AUD) | Final cost (AUD) | Variance | % |
|---|---|---:|---:|---:|---:|
| P18 | Place & Compact Gravel (CBR80) | 408,945 | 112,261 | -296,684 | -73% |
| P04 | Insitu Stabilisation | 438,809 | 223,782 | -215,027 | -49% |
| P06 | Cut to Spoil | 129,418 | 308,768 | +179,350 | +139% |
| P03 | Subgrade Preparation | 37,229 | 213,778 | +176,548 | +474% |
| P06 | Traffic Controllers | 195,103 | 38,276 | -156,827 | -80% |
| P18 | Subgrade Preparation | 131,923 | 3,484 | -128,439 | -97% |

![Work-package variance](reports/figures/06_workpackage_variance.svg)

Quantity changes dominate several of these. "Place & Compact Gravel (CBR80)" on P18 came in
297k under its budget because the quantity was cut, while "Cut to Spoil"
on P06 overran by 179k because more material had to be moved than estimated. A
variance report that only tracks rates misses both.

## How to run it

```bash
pip install -r requirements.txt

python data/download_raw.py        # fetch the eight workbooks, verify SHA-256
PYTHONPATH=src python -m evm.extract     # workbooks -> data/processed/
PYTHONPATH=src python -m evm.analyze     # -> reports/*.csv and reports/summary.json
PYTHONPATH=src python -m evm.figures     # -> reports/figures/*.png and *.svg
PYTHONPATH=src python -m evm.dashboard   # -> index.html

python -m unittest discover -s tests -v  # 19 tests
```

The notebook is generated and executed by `python scripts/build_notebook.py`, then
`jupyter nbconvert --to notebook --execute --inplace notebooks/evm_analysis.ipynb`.
`python scripts/build_readme.py` regenerates this file from `reports/`.

`index.html` is the interactive dashboard: portfolio curve, per-project detail, the forecast as it
stood in any month with its band, accuracy by rule and stage, and work-package variances. It embeds all
the data and loads Plotly from a CDN, so it needs no server.

## Repository map

```
data/download_raw.py        fetch and verify the eight source workbooks
data/raw/                   workbooks fetched by the script (not committed; CC BY 4.0)
data/processed/             tidy CSVs + validation.json
src/evm/extract.py          workbook parser and checks
src/evm/metrics.py          CPI, SPI, variances, portfolio curve
src/evm/forecast.py         the five EAC rules, the backtest, the uncertainty band
src/evm/analyze.py          one entry point that writes every report artefact
src/evm/figures.py          the README and notebook charts
src/evm/dashboard.py        builds index.html
tests/test_evm.py           formula, metric and extraction tests
notebooks/evm_analysis.ipynb the analysis, executed
reports/                    tables, summary.json, figures
scripts/                    notebook and README builders
```

## Limitations

- **Eight projects, one contractor, one region, 2011-2015.** Nothing here is an industry average. The
  error statistics rest on 61 project-months from eight projects, so the
  intervals are wide and the ranking of rules is fragile.
- **The portfolio finished under budget** (6.2% below), driven by two
  projects where scope was cut. That is why every rule over-forecasts on average: each assumes the remaining work is
  still wanted.
- **No schedule-risk model.** SPI is reported, but the forecast is a cost forecast. A probability of
  finishing by a date needs a duration model this dataset does not support.
- **No inflation adjustment and no time value of money.**
- **Earned value is taken from the workbook**, not rebuilt from quantities and rates, so the analysis
  inherits whatever rules the contractor used to claim progress.

## البيانات والمنهجية (بالعربية)

**المشروع.** هذا المستودع يحلّل التحكم في التكاليف لمشروع إنشائي باستخدام إدارة القيمة المكتسبة
(Earned Value Management): القيمة المخططة (PV)، والقيمة المكتسبة (EV)، والتكلفة الفعلية (AC)، ومؤشرات
الأداء CPI وSPI، وتحليل الانحرافات، ثم توقع التكلفة النهائية (EAC) مع بيان مدى عدم اليقين في هذا التوقع.
الهدف العملي أن يستطيع مدير التكاليف أن يقول ليس فقط «كم ستكلّفنا هذه الأعمال في النهاية» بل أيضًا
«ما مقدار الخطأ المتوقع في هذا الرقم».

**البيانات: حقيقية ومنشورة، وليست مُحاكاة.** كل رقم في هذا المستودع مأخوذ من تقارير التكلفة الشهرية
لمقاول إنشاءات، لثمانية مشاريع مدنية مكتملة، منشورة كبيانات مفتوحة برخصة CC BY 4.0:
Thiele, B., Ryan, M., Abbasi, A. (2020), *Project Portfolio Dataset*, figshare,
DOI 10.6084/m9.figshare.12998822، والورقة المرافقة في *Data in Brief* 34:106659.
لا يوجد في المستودع أي رقم مُولَّد أو مُقدَّر أو مُستكمل. المشاريع ثمانية، ميزانيتها بين
0.81M و3.19M دولار أسترالي، ونُفِّذت بين 2011 و2015.

**الطريقة.**
1. استخراج شهري لكل بند من بنود تقسيم العمل (WBS) من ورقة `Portfolio WBS` في كل مصنف: الكمية المخططة،
   والقيمة المخططة، والكمية الفعلية، والتكلفة الفعلية، والقيمة المكتسبة.
2. حساب المؤشرات: CPI = EV/AC وSPI = EV/PV، والانحرافات CV = EV−AC وSV = EV−PV، ونسبة الإنجاز EV/BAC.
3. تطبيق خمس قواعد معيارية لتوقع التكلفة النهائية EAC على كل شهر من كل مشروع.
4. مقارنة كل توقع بالتكلفة النهائية الفعلية — وهذا ممكن لأن المشاريع مكتملة — وحساب متوسط الخطأ المطلق
   النسبي (MAPE) والانحياز لكل قاعدة.
5. بناء فترة تنبؤية (80%) لكل قاعدة في كل مرحلة من مراحل المشروع عبر إعادة المعاينة (Bootstrap)
   لأخطائها التاريخية.

**النتائج.**
- إجمالي الميزانية 14.12M دولار أسترالي، والتكلفة النهائية
  13.24M دولار، أي أقل من الميزانية بنسبة 6.2%.
- مشروعان فقط من الثمانية تجاوزا الميزانية، وبفارق ضئيل (+1.5% كأكبر تجاوز)،
  بينما بلغ أكبر وفر 27.2% في مشروع خُفِّض نطاق أعماله.
- مؤشر أداء التكلفة للمحفظة عند الإنجاز 1.067.
- أفضل قاعدة توقع كانت الأبسط: `EAC = AC + (BAC − EV)` بمتوسط خطأ 5.7%، وأسوأها القاعدة
  المركّبة `EAC = AC + (BAC − EV) / (CPI × SPI)` بمتوسط خطأ 17.4%. أي أن إدخال أداء الجدول
  الزمني في توقع التكلفة زاد الخطأ في هذه المحفظة.
- مؤشر التكلفة عند منتصف المشروع يرتبط بمؤشر التكلفة النهائي بمعامل ارتباط 0.87 (ثمانية مشاريع).
- عند منتصف المشروع يبلغ عرض فترة الثقة 80% حول التوقع نحو 12%
  من قيمة التوقع، وهذا هو القدر الحقيقي من عدم اليقين الذي يجب أن يُعرض مع الرقم.

**القيود.** ثمانية مشاريع لمقاول واحد في منطقة واحدة، فلا تصلح كمتوسط للقطاع. الأرقام بالدولار
الأسترالي دون تعديل تضخم. لا يوجد نموذج لمخاطر الجدول الزمني، والتوقع هنا توقع تكلفة فقط. القيمة
المكتسبة مأخوذة من المصنف كما هي ولم تُعَد حسبتها.

**كيفية التشغيل.**

```bash
pip install -r requirements.txt
python data/download_raw.py
PYTHONPATH=src python -m evm.extract
PYTHONPATH=src python -m evm.analyze
PYTHONPATH=src python -m evm.figures
PYTHONPATH=src python -m evm.dashboard
python -m unittest discover -s tests -v
```

لوحة المعلومات التفاعلية في الملف `index.html`، والتحليل الكامل في
`notebooks/evm_analysis.ipynb`.

---

## Licence

Code: MIT. Data: CC BY 4.0, as published by Thiele, Ryan and Abbasi (2020); the original workbooks are
fetched unmodified into `data/raw/` by `data/download_raw.py` and checked against published SHA-256 hashes.
