# Drafts for other places

Nothing here has been posted.

## YouTube

**Title:** ODK Central to Power BI: a Monitoring and Evaluation Pipeline Tested on Known Truth

**Description:**

```
Can a monitoring and evaluation pipeline find the right answer? This one is tested on synthetic data with a known effect planted in it. A survey form on a local ODK Central, daily data checks that write back to the server, dbt indicators, a registered difference-in-differences evaluation, a quarterly report, and Power BI as code.

The programme is fictional and all survey data is synthetic. Not affiliated with ODK, KoboToolbox, WHO or Microsoft.

This is a captioned slideshow made from saved output and charts, not a screen recording.

Code: https://github.com/matidesalegn/odk-kobo-merl-pipeline
```

**Tags:** odk central, kobotoolbox, monitoring and evaluation, merl, data quality, dbt, duckdb, power bi, tmdl, difference in differences, survey data, airflow, data engineering

## GitHub

**About (350 characters or fewer):** A reproducible MERL system on synthetic data for a fictional health programme: XLSForm as code, local ODK Central, KoboToolbox adapter, data quality checks with write-back, dbt indicators, a registered difference-in-differences evaluation, a quarterly report, Airflow, and Power BI as code (TMDL and PBIR).

**Topics:** odk, odk-central, kobotoolbox, xlsform, monitoring-and-evaluation, merl, data-quality, dbt, duckdb, airflow, power-bi, tmdl, difference-in-differences, synthetic-data

## CV bullet

<!-- begin:cv -->
- Built an open-source monitoring and evaluation pipeline on synthetic health facility data: ODK Central and KoboToolbox extraction, automated quality checks (92% of seeded problems found), 7 dbt indicators, a difference-in-differences evaluation that recovered a planted effect (8.4 against 8.0 points), and Power BI as code.
<!-- end:cv -->

## LinkedIn post (150 words or fewer)

<!-- begin:post -->
How do you know an evaluation pipeline gives the right answer? Plant one and see if it comes back.

I built an open-source MERL system on synthetic data. A fictional health programme, 320 facilities, two survey rounds on a local ODK Central.

The generator put in an effect of 8.0 points. The pipeline estimated 8.4, with a 95% interval of 4.3 to 12.6. The analysis plan was committed before the endline data existed.

It also seeds bad records. The daily checks found 92% of them at baseline and wrote the flags back to the server for the supervisors.

From there: dbt indicators, a quarterly report, and a Power BI model as text files.

Everything is synthetic. No real facility, no real impact.

Code: [link]
<!-- end:post -->
