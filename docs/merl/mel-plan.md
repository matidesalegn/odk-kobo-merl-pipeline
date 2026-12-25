# MEL plan

For a fictional programme, with synthetic data. It ties the other pages together: what is measured, how, when,
by whom, and what happens with the results.

## Indicators and sources

Seven indicators, three outputs and four outcomes. The definitions live in `config/indicators.yaml`, and each
one has a [reference sheet](pirs/README.md). The [logframe](logframe.md) shows where each one sits.

| Source | What it gives | Tool |
| --- | --- | --- |
| Facility readiness survey, two rounds | OP1, OC1 to OC4 | XLSForm on ODK Central or KoboToolbox |
| Programme activity log | OP2, OP3 | A CSV export |
| Routine assessments 2023 to 2025 | The pre-programme trend check | A CSV export |

## Collection schedule, 2026

| When | What |
| --- | --- |
| January | Form built, validated and tested. Sample drawn. |
| 2 to 13 February | Baseline survey, 16 enumerators, 10 working days |
| April to June | Kits delivered |
| April to September | Monthly supervision visits |
| 5 to 16 October | Endline survey, same facilities. The form changes to version 2 in the second week. |
| November | Evaluation, quarterly report, learning meeting |

## Responsibilities (fictional roles)

| Role | Does |
| --- | --- |
| MEL manager | Owns this plan, the indicator list and the targets |
| Field supervisor, one per region | Reads the daily check report, answers the flags on ODK Central, calls back facilities |
| Enumerator | Collects data, corrects records that come back with issues |
| Data engineer | Runs the pipeline, fixes failures with the [runbook](../runbook.md) |
| Evaluation lead | Writes the pre-analysis plan, runs the analysis once |
| Programme manager | Owns the action tracker |

## Data quality schedule

| When | Check |
| --- | --- |
| In the form | Required answers, ranges, skip logic, choice filters |
| Every day of a survey | High-frequency checks, with flags and comments on ODK Central |
| After each round | [Data quality assessment](dqa.md) against the five standards |
| Between rounds | Refresher training for enumerators with 30% or more of their records flagged |

## Reporting calendar

| Report | Reader | When |
| --- | --- | --- |
| Daily check report (HTML) | Field supervisors | Each survey day |
| Indicator tracking table (CSV and Excel) | Programme manager | After each round |
| Power BI report | Programme and district teams | Refreshed after each run |
| Quarterly MERL report (HTML and PDF) | Management and partners | End of the quarter |

## Learning agenda and actions

The questions the programme wants answered are in the [learning agenda](learning-agenda.md). Findings become
actions, with an owner and a due date, in the [action tracker](action-tracker.md).

## Data responsibility

Consent is asked first and recorded. Names and phone numbers are pseudonymised before storage. Public files
hold no exact locations, and no result for fewer than 5 facilities. See
[DATA-RESPONSIBILITY.md](../../DATA-RESPONSIBILITY.md).
