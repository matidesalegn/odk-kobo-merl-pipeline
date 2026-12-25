# odk-kobo-merl-pipeline

A working monitoring, evaluation, research and learning (MERL) system, from the survey form to the quarterly
report. It runs on real tools with **synthetic data for a fictional programme**.

## In plain words

A fictional health programme gives equipment kits and supervision visits to small health centres. Did it help?
To find out, enumerators visit the same facilities before and after, with a survey on a phone. This project does
everything that happens around those visits. It builds the form, collects the records on a local server, finds
bad records and sends them back for correction, turns the rest into seven indicators, compares supported districts
with others, and writes the report. All the data is made up by a generator that hides a known effect and known
mistakes in it. So the project can check its own answers against the truth.

> Everything about people and facilities is synthetic. Only the district boundaries are real. The evaluation
> recovers an effect that the generator put in. It says nothing about any real programme.
> Not affiliated with ODK, KoboToolbox, WHO or Microsoft.

![Captioned slideshow made from saved output, not a screen recording](docs/images/walkthrough.gif)

*A [41-second captioned slideshow](docs/video/walkthrough.mp4) (also [on YouTube](https://youtu.be/OQVkllmInTU)) made from saved output and charts, not a screen
recording.*

## How it fits together

```mermaid
flowchart LR
  subgraph Collect
    F[XLSForm as code] --> C[Local ODK Central]
    G[Synthetic field teams] --> C
    K[Recorded KoboToolbox<br/>API fixtures]
  end
  subgraph Check
    C -->|OData and REST,<br/>only what changed| E[Extract and<br/>pseudonymise]
    K --> E
    E --> H[High-frequency checks]
    H -->|review state<br/>and comment| C
    H --> Q[Data quality assessment]
  end
  subgraph Use
    E --> D[dbt indicators<br/>on DuckDB]
    Q --> D
    D --> V[Evaluation and<br/>research question]
    D --> X[Exports]
    V --> X
    X --> P[Power BI model<br/>and report as text]
    X --> R[Quarterly report<br/>HTML and PDF]
    R --> L[Learning agenda and<br/>action tracker]
    L -->|refresher training| G
  end
  A[Airflow, every 15 minutes] -.-> E
```

## The MERL cycle

- **Monitoring:** two survey rounds on ODK Central, daily checks, and an [indicator tracking table](exports/indicator_tracking_table.csv).
- **Evaluation:** difference-in-differences against a [plan](docs/merl/pre-analysis-plan.md) that was committed before the endline existed. [Results](docs/merl/evaluation.md).
- **Research:** one registered question, [which domain explains most of the variation](docs/merl/evaluation.md#research-question).
- **Learning:** a [quarterly report](reports/quarterly-report.pdf) with three findings, each tied to an [action](docs/merl/action-tracker.md).

## Quick start

You need Linux, Docker with Compose, [uv](https://docs.astral.sh/uv/), Java 11 or newer (for ODK Validate),
the Cairo library (`libcairo2`, on most desktops already) and `make`. A laptop with 16 GB of memory is enough. The
local ODK Central used about 1.2 GB here.

```bash
git clone https://github.com/matidesalegn/odk-kobo-merl-pipeline
cd odk-kobo-merl-pipeline
make demo        # form, server, two survey rounds, checks, indicators, evaluation, report
make test        # offline tests
make test-live   # the extractor against your local ODK Central
make airflow     # the same pipeline on a schedule, http://localhost:8088
```

From a clean clone, `make demo` took about 3 minutes on 23 December 2026, on a cloud machine with 16 GB of memory
that already had the Docker images. The first run on a new machine also downloads those images. Then open `reports/quarterly-report.html`. The server is at
https://localhost:8443, and its password is in `central/.state/credentials.env`. `make help` lists the rest.

## Results

Every number below comes from a run of this repository. `merl docs` writes the tables from `exports/`, and a test
fails when they disagree.

<!-- begin:results -->
| What | Result, run of 23 December 2026 |
|:--|:--|
| Facilities in the sampling frame, and sampled | 837, 320 |
| Submissions sent to the local ODK Central and kept | 644 in two rounds and two form versions |
| Submissions edited, and deleted, on the server | 39, 4 |
| Records with an HFC comment and review state written back | 134 |
| HFC precision and recall, baseline | 89%, 92% (88 seeded problems) |
| HFC precision and recall, endline | 79%, 88% (52 seeded problems) |
| DQA metrics inside their limit | 8 of 13 at baseline, 11 of 14 at the endline |
| Indicators that met their target | 4 of 7, the others within 10% |
| Estimated effect, and injected effect | 8.4 points (95% interval 4.3 to 12.6), 8.0 points |
| dbt models and tests | 60 passed, 0 failed |
| Python tests, offline | 166 passed, 0 failed, 1 skipped without a pipeline run |
| Python test against the local ODK Central | 1 passed, 0 failed |
| DAX tests in the published Power BI model | 43 passed, 0 failed |
<!-- end:results -->

### Indicator tracking table, endline

<!-- begin:itt -->
| Code | Indicator | Unit | Baseline | Target | Actual | Achieved | Planned change reached | Status |
|:--|:--|:--|--:|--:|--:|--:|--:|:--|
| OP1 | Facilities assessed | facilities | 314 | 304 | 300 | 99% |  | Close |
| OP2 | Supportive supervision visits held | visits |  | 1,650 | 1,558 | 94% |  | Close |
| OP3 | Equipment kits delivered | kits |  | 420 | 391 | 93% |  | Close |
| OC1 | Mean readiness index | points | 58.4 | 66.0 | 69.1 (± 1.6) | 105% | 141% | Met |
| OC2 | Facilities with a readiness index of 70 or more | % | 27.6 | 45.0 | 48.6 (± 5.5) | 108% | 121% | Met |
| OC3 | Facilities with all tracer medicines in stock | % | 21.8 | 30.0 | 39.2 (± 6.4) | 131% | 211% | Met |
| OC4 | Facilities with all basic equipment working | % | 14.5 | 35.0 | 36.1 (± 5.9) | 103% | 105% | Met |
<!-- end:itt -->

### What the checks caught

The generator plants duplicates, interviews that are too short, impossible numbers, GPS points outside the
district, contradictions and late edits. It also plants honest records that only look wrong. The checks do not
see the list of planted problems.

<!-- begin:hfc -->
| Check | Baseline: seeded | flagged | precision | recall | Endline: seeded | flagged | precision | recall |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|
| Duplicate visit | 12 | 12 | 100% | 100% | 9 | 9 | 100% | 100% |
| Interview too short | 16 | 17 | 82% | 88% | 13 | 11 | 73% | 62% |
| Value out of range | 14 | 16 | 81% | 93% | 9 | 14 | 64% | 100% |
| GPS outside the district | 23 | 20 | 95% | 83% | 8 | 7 | 100% | 88% |
| Answers contradict each other | 12 | 12 | 100% | 100% | 7 | 7 | 100% | 100% |
| Scored answer edited after submission | 11 | 14 | 79% | 100% | 6 | 10 | 60% | 100% |
| **All checks, added up** | 88 | 91 | 89% | 92% | 52 | 58 | 79% | 88% |
<!-- end:hfc -->

The assessment against the five data quality standards is in [docs/merl/dqa.md](docs/merl/dqa.md).

### The evaluation, next to the truth

<!-- begin:effect -->
**Estimate: 8.4 points, 95% interval 4.3 to 12.6. Injected: 8.0 points.** The estimate is 0.4 points above the truth, and the interval contains it. Run of 23 December 2026, 294 facilities in 16 districts, p = 0.0010 (wild cluster bootstrap p = 0.0006).
<!-- end:effect -->

![Change by group, the estimate next to the injected effect, and the years before the programme](reports/figures/evaluation.png)

### Did the feedback loop close?

<!-- begin:loop -->
The 5 enumerators with 30% or more of their baseline records flagged had refresher training. Their flag rate went from 42.5% to 22.3%. The other 11 went from 14.2% to 16.3%.
<!-- end:loop -->

Part of that fall would come without training, and the generator builds in an improvement. The point is that the
loop ran from end to end, through the server.

## Power BI

The semantic model (TMDL) and the report (PBIR) are text files, generated from the indicator list. Six pages, one
role for each region. The [Power BI page](powerbi/README.md) says exactly what was checked and what was not.

Published to a Power BI workspace on 23 December 2026 from Ubuntu, with the script in this repository. The refresh
completed, and all 43 DAX tests passed there. The region roles have not been tested in Power BI yet.

![Indicator detail page in Power BI: one indicator by district, facility type, region and study group](docs/images/screens/powerbi-indicator.png)

*Screenshot of the published report, 23 December 2026. All data is synthetic.*

The screenshots also showed cut names and hidden columns on other pages, so the layout of four pages was changed
after that. The picture below shows the new first page. A script drew it, so it is not a screenshot.

![Layout preview of the overview page, drawn by a script. Not a Power BI screenshot.](docs/images/powerbi-preview-overview.png)

## Where things are

| Folder | What |
| --- | --- |
| `forms/` | The XLSForm, built from CSV files, in two versions |
| `config/` | Programme design, readiness items, checks, indicators and schedule |
| `src/merl/` | The generator, extractors, checks, evaluation, exports and report |
| `dbt/` | Indicator models and their tests |
| `powerbi/` | The model, the report, the DAX tests and the publish script |
| `airflow/` | The scheduled pipeline |
| `docs/merl/` | Theory of change, logframe, MEL plan, indicator sheets, DQA, evaluation, learning agenda, action tracker |
| [docs/decisions.md](docs/decisions.md) | Why it is built this way |
| [docs/runbook.md](docs/runbook.md) | What to do when something breaks |
| [DATA-RESPONSIBILITY.md](DATA-RESPONSIBILITY.md) | Consent, pseudonyms, locations and small cells |

## Limits

- The data is synthetic, and the generator follows the model that the evaluation uses. Real data is messier.
- 16 districts give a wide interval. One run shows one draw, not the bias of the method.
- The KoboToolbox part runs on API answers recorded from a local KoboToolbox. No live account was used.
- The region roles have not been tested in Power BI. The new layout of four report pages has been checked in the
  script's preview, not in Power BI.
- There are no screenshots of the ODK Central or Enketo pages yet. [docs/video](docs/video/README.md) lists them.
- Facilities always confirm the kit deliveries, because the generator does not plant false ones.
- `make demo` ran in a cloud container, not on a laptop. Some download hosts were blocked there, so the ODK Central
  images were built from the same official release with a small local override. The normal path in
  `central/up.sh`, with the official images, still needs its first run.
- The GitHub workflow is set up, run locally. No run has passed on GitHub.

## What I would do next

- Run the evaluation over a few hundred seeds and report bias and coverage.
- Test each region role in Power BI.
- Add a third round to see whether kits still work after a year.
- Compare the readiness index with routine health data.

## Licence and credits

Code: [MIT](LICENSE). District boundaries: [Natural Earth](https://www.naturalearthdata.com/), public domain.
Built with [ODK Central](https://docs.getodk.org/central-intro/), [KoboToolbox](https://www.kobotoolbox.org/),
pyxform, pyodk, dbt, DuckDB, Quarto, Typst and Apache Airflow. The readiness domains follow the style of the WHO
Service Availability and Readiness Assessment, with a shorter list of items, so results cannot be compared with
SARA.

Made by Matiwos Desalegn, Addis Ababa.
