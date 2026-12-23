# Data quality assessment

Five standards, after the common practice for programme data: validity, integrity, precision, reliability and
timeliness. Each standard has metrics with a limit that was set before the results were seen. The metrics run
after every round (`merl dqa`), and the marts and the report read them.

| Standard | The question it answers |
| --- | --- |
| Validity | Do the values measure what they should, in the right place and range? |
| Integrity | Could the data have been changed or doubled? |
| Precision | Are the estimates exact enough to act on? |
| Reliability | Would the same method give the same answer again? |
| Timeliness | Did the data arrive in time to be used? |

## Results

<!-- begin:dqa -->
| Standard | Metric | Limit | Baseline | Endline |
|:--|:--|:--|--:|--:|
| Integrity | Records that are not duplicates | at least 98% | 96.4% **not met** | 97.1% **not met** |
| Integrity | Records with no contradictions | at least 95% | 96.3% met | 97.7% met |
| Integrity | Records with no late edit to a scored answer | at least 98% | 95.7% **not met** | 96.8% **not met** |
| Precision | Margin of error of the mean readiness index | at most 3 points | 1.1 met | 1.1 met |
| Precision | Margin of error of the share of facilities at 70 or more | at most 6 points | 2.6 met | 3.5 met |
| Precision | Optional numbers left blank | at most 5% | 3.8% met | 1.8% met |
| Reliability | Interviews of a plausible length | at least 95% | 94.8% **not met** | 96.4% met |
| Reliability | Kits confirmed by facilities, as a share of programme records | at least 95% |  | 100.0% met |
| Reliability | Records where the index on the tablet equals the pipeline's | at least 98% | 100.0% met | 100.0% met |
| Timeliness | Interviews inside the planned survey window | at least 95% | 99.7% met | 99.0% met |
| Timeliness | Records sent within 2 days of the interview | at least 90% | 83.1% **not met** | 84.6% **not met** |
| Validity | Records with GPS inside the district | at least 95% | 94.0% **not met** | 97.8% met |
| Validity | Records with every number in range | at least 95% | 95.1% met | 95.5% met |
| Validity | Sampled facilities with a completed interview | at least 90% | 98.1% met | 93.8% met |
<!-- end:dqa -->

How to read it: a metric outside its limit does not stop the pipeline. It goes to the action tracker with an
owner. The kit check is 100% by construction, because the generator does not create false delivery records.

## High-frequency checks

The checks run on every record as it arrives. The generator keeps a list of the problems that it planted. The
checks never read that list. Only the scoring step does, afterwards.

- **Precision:** of the flags raised, the share that were planted problems.
- **Recall:** of the planted problems, the share that the checks found.

<!-- begin:hfc -->
| Check | Baseline: seeded | flagged | precision | recall | Endline: seeded | flagged | precision | recall |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|
| Duplicate visit | 12 | 12 | 100% | 100% | 9 | 9 | 100% | 100% |
| Interview too short | 16 | 17 | 82% | 88% | 13 | 11 | 73% | 62% |
| Value out of range | 14 | 16 | 81% | 93% | 9 | 14 | 64% | 100% |
| GPS outside the district | 23 | 20 | 95% | 83% | 8 | 7 | 100% | 88% |
| Answers contradict each other | 12 | 12 | 100% | 100% | 7 | 7 | 100% | 100% |
| Scored answer edited after submission | 11 | 14 | 79% | 100% | 6 | 10 | 60% | 100% |
| **All checks, by record** | 88 | 91 | 89% | 92% | 52 | 58 | 79% | 88% |
<!-- end:hfc -->

Why some flags are wrong or missing: the generator also plants honest records that look odd, such as a quick
interview in a small facility, a point near a district border or a late correction that is right. It also
plants GPS errors that stay inside the district, which this check cannot see.

## Closing the loop

1. A flagged record gets the review state "has issues" and a comment on ODK Central that says what is wrong.
2. The supervisor corrects the record or answers the comment there.
3. The next extract reads the edit and the new review state, and the checks run again.
4. Before the endline, the list of enumerators for refresher training is read back from Central, not from the
   warehouse. It uses only what a supervisor can see on the server.

<!-- begin:loop -->
The 5 enumerators with 30% or more of their baseline records flagged had refresher training. Their flag rate went from 42.5% to 22.3%. The other 11 went from 14.2% to 16.3%.
<!-- end:loop -->

Two cautions. The worst scores in one round tend to improve in the next even without training. And the
generator lowers the problem rate of retrained enumerators on purpose, so this shows that the loop works
from end to end. It does not show that training works.
