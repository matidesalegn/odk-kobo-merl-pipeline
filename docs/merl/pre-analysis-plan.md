# Pre-analysis plan

Written and committed on 23 December 2026, after the synthetic baseline was generated and before the
synthetic endline was. The generator refuses to make the endline without this file, and it stores the
file's SHA-256 in the endline manifest. The git history shows the order.

## What was known when this was written

- The baseline data had been generated, extracted, checked and summarised.
- No endline record had been generated.
- The author wrote the generator and knows that it injects an effect of 8.0 points on the readiness index.
  This plan is not blind. It fixes the method in advance. It does not hide the answer from the author.

## Evaluation questions

1. Did the programme raise the mean readiness index of supported facilities? (primary)
2. Did it raise the share of facilities at 70 or more, with all tracer medicines, and with all basic
   equipment working? (secondary)
3. Which readiness domains changed? (secondary)

## Design

- Two survey rounds, February and October 2026, in 8 intervention and 8 comparison districts, two of each in
  every region. Districts were chosen by the programme, not at random.
- The same facilities are visited in both rounds. Sample: 320 of 837 facilities, stratified by district and
  facility type.
- Estimand: the average effect on supported facilities in the sampling frame (the ATT), whether or not a
  facility used its kit.

## Data preparation, fixed in advance

- Use live records with consent. If a facility has two or more visits in a round, keep the first by start time.
- Keep records with other quality flags in the primary analysis. A sensitivity analysis drops them.
- Do not change any answer by hand.
- Weight: frame size of the stratum divided by the facilities with data in both rounds in that stratum.

## Primary analysis

Take each facility's change in the index from baseline to endline and fit, by weighted least squares:

```
change = a + effect * intervention + region dummies + error
```

- This is difference-in-differences on a balanced panel.
- Standard errors: clustered by district with the CR2 small-sample correction.
- 95% confidence interval: t distribution with 11 degrees of freedom (16 districts less 5 terms that vary
  only between districts).
- Second p-value: wild cluster bootstrap with Rademacher weights, the null imposed, 4,999 draws.
- With a standard deviation of change of 9 points and an intra-district correlation of 0.05, the smallest
  effect this design finds with 80% power is about 4.4 points.

## Secondary analyses

- The same model for OC2, OC3, OC4 and the five domain scores. P-values are adjusted with Holm's method
  over these eight outcomes.

## The parallel-trends assumption

Two survey rounds cannot test parallel trends. There is no earlier round to compare. So this project adds a
second synthetic source: routine assessments of the same facilities in 2023, 2024 and 2025, before the
programme. The check uses only those three years, because the routine tool is not the survey tool.

- Model: index on facility effects, year effects, and intervention by year, with 2025 as the reference.
- Test 1: the two pre-programme interactions are jointly zero. Report the F test, clustered by district.
- Test 2: the difference in yearly trend between the groups. Its 90% confidence interval must lie inside
  plus or minus 1.5 points a year.
- The check passes if test 1 has p above 0.10 and test 2 holds. If it fails, report the effect with that
  warning, and do not change the model.
- A pass supports the assumption for the years before 2026. It cannot prove it for 2026.

## Sensitivity analyses

1. Unweighted.
2. Without region dummies.
3. Without records that carry any high-frequency check flag.
4. Endline index on baseline index and intervention (ANCOVA).
5. Attrition: compare the baseline index of facilities lost and kept, by group.

## Baseline balance

Report the difference between groups in the baseline index, each domain score, the facility type mix and staff
numbers. No test decides which variables to adjust for.

## Comparison with the truth

Report the estimate next to the injected effect of 8.0 points, the bias, and whether the interval covers it.

## Research question, registered here

Which readiness domain explains the largest share of the variation in the readiness index between
facilities?

- Data: all facilities in the endline round, weighted.
- Method: the index is the mean of the five domain scores, so its variance splits exactly. The share of a
  domain is the covariance of (domain score / 5) with the index, divided by the variance of the index.
- Uncertainty: 2,000 bootstrap samples of districts, percentile intervals.
- Hypothesis: diagnostic capacity has the largest share, because small facilities often have no laboratory.
- Rule: call the question settled only if the 95% interval of the gap between diagnostic capacity and the
  next largest share is above zero.
- Known limit: the baseline data had been seen, and the author knows the generator. The endline answer
  confirms or rejects the hypothesis within this synthetic world only.
