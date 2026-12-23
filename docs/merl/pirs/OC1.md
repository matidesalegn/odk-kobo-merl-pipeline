# OC1: Mean readiness index

Performance Indicator Reference Sheet. Fictional programme, synthetic data.
Generated from `config/indicators.yaml` by `merl pirs`. Edit the YAML, not this page.

| Field | Value |
| --- | --- |
| Level | Outcome |
| Definition | Mean of the five domain scores, each the share of its items present and working today (0 to 100). |
| Unit | points |
| Numerator | Sum over facilities of weight times readiness index |
| Denominator | Sum of weights |
| Disaggregation | group, region, district, facility type |
| Scope | Supported facilities |
| Data source | Facility readiness survey (ODK Central or KoboToolbox) |
| Method | Design-weighted mean with non-response adjustment. 95% interval from linearised standard errors. |
| Frequency | Each survey round |
| Baseline | 58.4 points (synthetic data) |
| Targets | Endline 66.0 points |
| DQA notes | The index on the tablet is compared with the index the pipeline computes. |
| Limitations | In the style of the WHO SARA index, with a shorter item list, so not comparable with SARA results. |
