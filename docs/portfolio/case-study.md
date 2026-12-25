# Case study draft

**Title (80 characters or fewer):** MERL pipeline on ODK and KoboToolbox: survey to Power BI, tested on known truth

**Summary (160 characters or fewer):** A fictional health programme, two synthetic survey rounds and a planted effect. The pipeline checks the data, finds the effect and reports it.

**Stack:** ODK Central, KoboToolbox API, XLSForm, Python, DuckDB, dbt, Airflow, Power BI (TMDL, PBIR, DAX), Quarto, Typst, Docker

## The problem

Programme data often arrives late, with mistakes, and is used once a year. A good MERL system catches mistakes while
the team is still in the field, and shows whether the programme worked. It is hard to prove that such a system
gives right answers, because nobody knows the truth. Here the truth is known, because the data is synthetic.

## What I built

- A survey form as code, a local ODK Central server and a generator for field teams, mistakes included.
- An extractor that takes only what changed, handles edits, deletions and a renamed question, and stores no names.
- Daily checks that write their findings back to the server as comments and review states.
- Seven tested indicators, a registered evaluation, a quarterly report, and a Power BI model and report as text.

## Results

All from one run on synthetic data.

<!-- begin:case_results -->
- Found 92% of the seeded data problems at baseline, and 89% of the flags were right.
- Estimated an effect of 8.4 points (95% interval 4.3 to 12.6) where the generator had put in 8.0.
- Wrote 134 flagged records back to a local ODK Central as comments and review states.
- Extracted 644 synthetic submissions across two form versions. A second run writes 0 rows.
- Built 7 indicators in dbt with 60 models and tests passing, and 166 Python tests.
- Published the Power BI model and report from text files. 43 DAX tests passed there.
<!-- end:case_results -->

## Limits

Synthetic data and a fictional programme. The evaluation recovers an effect that the generator put in. The
KoboToolbox part uses recorded API answers. The region roles in the Power BI model have not been tested in Power BI
yet.
