# Evaluation and research

**This is a test of a method on synthetic data. The generator planted the effect that the evaluation finds.
Nothing here is evidence about a real programme.**

The method was fixed in the [pre-analysis plan](pre-analysis-plan.md), which was committed before the endline
data was generated. The generator refuses to make an endline without the plan, and it stores the plan's
SHA-256. The git tag `pre-analysis-plan` marks the commit. The author wrote the generator and knew the
planted effect, so the plan is not blind.

## Questions

1. Did the programme raise the mean readiness index of supported facilities? (primary)
2. Did it raise the share of facilities at 70 or more, with all tracer medicines, and with all basic equipment
   working? (secondary)
3. Which readiness domains changed? (secondary)

## Design

- Two rounds, February and October 2026. 8 intervention and 8 comparison districts, two of each in every
  region. The programme chose the districts. They were not drawn at random.
- 320 of 837 facilities, stratified by district and facility type. The same facilities in both rounds.
- Weights: the number of facilities in the stratum divided by the number with data in both rounds.
- Difference-in-differences on the balanced panel, with region dummies.
- Standard errors clustered by district (CR2), t distribution with 11 degrees of freedom, and a wild cluster
  bootstrap as a second test. 16 clusters are few, so the usual clustered errors would be too small.

## Were the groups alike at baseline?

<!-- begin:balance -->
| Baseline value | Intervention | Comparison | Standardised difference |
|:--|--:|--:|--:|
| Readiness index | 58.4 | 56.6 | 0.10 |
| Amenities score | 56.7 | 53.7 | 0.14 |
| Equipment score | 67.8 | 67.8 | -0.00 |
| Precautions score | 63.6 | 63.2 | 0.02 |
| Diagnostics score | 48.8 | 45.8 | 0.11 |
| Medicines score | 55.3 | 52.8 | 0.12 |
| Health Centre II (%) | 56.5 | 56.2 | 0.01 |
| Health Centre III (%) | 29.0 | 31.2 | -0.05 |
| Health Centre IV (%) | 14.5 | 12.5 | 0.05 |
| Staff posted | 11.8 | 12.3 | -0.03 |
<!-- end:balance -->

## Who was lost between rounds?

<!-- begin:attrition -->
| Group | Status | Facilities | Baseline index |
|:--|:--|--:|--:|
| Comparison | Kept | 151 | 60.0 |
| Comparison | Lost | 8 | 54.3 |
| Intervention | Kept | 143 | 61.7 |
| Intervention | Lost | 12 | 55.2 |
<!-- end:attrition -->

Facilities that were lost had a lower baseline index in both groups. The loss is a little larger in the
intervention group. It is small, but it could bias the result if the lost facilities would have changed
differently.

## Did the groups move together before the programme?

Two survey rounds cannot answer this, because there is only one round before the programme. The project adds
a second synthetic source: routine assessments of the same facilities in 2023, 2024 and 2025. See
[decisions](../decisions.md#parallel-trends).

<!-- begin:trends -->
| Year | Gap against 2025, points | 95% interval |
|:--|--:|--:|
| 2023 | 0.59 | -1.5 to 2.6 |
| 2024 | 0.75 | -1.2 to 2.7 |
| 2025 | 0.00 | reference year |

Test 1: joint p = 0.72, above the limit of 0.10. Test 2: the difference in yearly trend is -0.29 points, 90% interval -1.14 to 0.55, inside the limit of 1.5. The check passes.
<!-- end:trends -->

A pass supports the assumption for the years before 2026. It cannot prove it for 2026.

## Result

<!-- begin:effect -->
**Estimate: 8.4 points, 95% interval 4.3 to 12.6. Injected: 8.0 points.** The estimate is 0.4 points above the truth, and the interval contains it. Run of 23 December 2026, 294 facilities in 16 districts, p = 0.0010 (wild cluster bootstrap p = 0.0006).
<!-- end:effect -->

The interval is wide, because 16 districts carry the information. The data fits an effect of 5 points and an
effect of 12 points.

## All registered analyses

<!-- begin:effects -->
| Analysis | Outcome | Estimate | 95% interval | p | Holm p | Injected |
|:--|:--|--:|--:|--:|--:|--:|
| Primary | Mean readiness index | 8.4 | 4.3 to 12.6 | 0.0010 |  | 8.0 |
| Secondary | Index of 70 or more | 13.7 | 1.0 to 26.5 | 0.0372 | 0.074 |  |
| Secondary | All tracer medicines in stock | 16.3 | 4.0 to 28.6 | 0.0142 | 0.043 |  |
| Secondary | All basic equipment working | 18.1 | 7.2 to 29.1 | 0.0039 | 0.024 |  |
| Secondary | Amenities score | 1.9 | -3.2 to 7.0 | 0.4405 | 0.440 | 2.6 |
| Secondary | Diagnostics score | 7.1 | 3.1 to 11.2 | 0.0027 | 0.022 | 5.7 |
| Secondary | Equipment score | 13.2 | 5.4 to 21.0 | 0.0034 | 0.024 | 11.5 |
| Secondary | Medicines score | 9.3 | 3.0 to 15.6 | 0.0077 | 0.034 | 9.9 |
| Secondary | Precautions score | 10.7 | 3.6 to 17.9 | 0.0069 | 0.034 | 10.3 |
| Sensitivity | Unweighted | 8.1 | 4.3 to 11.9 | 0.0007 |  | 8.0 |
| Sensitivity | Without region dummies | 8.4 | 4.6 to 12.2 | 0.0003 |  | 8.0 |
| Sensitivity | Without flagged records | 9.6 | 5.3 to 13.8 | 0.0004 |  | 8.0 |
| Sensitivity | ANCOVA | 8.8 | 4.6 to 13.0 | 0.0007 |  | 8.0 |
<!-- end:effects -->

<!-- begin:secondary -->
After Holm's correction, 6 of 8 secondary outcomes stay below 0.05: all tracer medicines in stock, all basic equipment working, diagnostics score, equipment score, medicines score, precautions score. These do not: index of 70 or more, amenities score.
<!-- end:secondary -->

The primary outcome has no Holm value, because it is the only primary test. The injected column is empty where
the generator does not define an effect on that measure.

## Research question

**Which readiness domain explains the largest share of the variation in the readiness index between
facilities?** Registered in the same plan, with the hypothesis that it is diagnostic capacity.

The index is the mean of five domain scores, so its variance splits exactly into five parts.

<!-- begin:research -->
| Domain | Share of the variation | 95% interval |
|:--|--:|--:|
| Diagnostics | 25.4% | 23.3% to 28.2% |
| Medicines | 20.6% | 18.6% to 22.3% |
| Amenities | 18.7% | 17.4% to 20.0% |
| Precautions | 17.8% | 15.3% to 20.3% |
| Equipment | 17.5% | 14.5% to 20.5% |

Diagnostics explains the largest share. Its lead over the next domain is 4.8 percentage points (95% interval 1.8 to 8.2), so by the rule in the plan the ranking of the first place is settled.
<!-- end:research -->

Limits of this answer: the author knew the generator and had seen the baseline. The shares describe this
synthetic world. A large share means that facilities differ most there. It does not mean that investing there
gives the largest gain.

## Limits

- One planted effect in one synthetic world. A single run says little about bias. A simulation over many seeds
  would, and it is on the list of next steps.
- The programme's districts were not random, so the result rests on the parallel-trends assumption.
- The generator follows the model that the evaluation uses. Real data would not be this kind.
- Kits and supervision came together, so the design cannot separate them.
- Answers are what respondents and enumerators recorded. Flagged records stay in the primary analysis, as
  planned.
