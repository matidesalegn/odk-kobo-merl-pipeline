# Theory of change

A fictional programme, with synthetic data. It supports primary health facilities with two things: an
equipment kit and supportive supervision visits.

```mermaid
flowchart LR
  subgraph Activities
    A1[Deliver equipment kits]
    A2[Hold supportive supervision visits]
    A3[Share survey findings with district teams]
  end
  subgraph Outputs
    O1[OP3 Kits delivered]
    O2[OP2 Supervision visits held]
    O3[OP1 Facilities assessed]
  end
  subgraph Outcomes
    C1[OC4 Basic equipment works]
    C2[Staff follow standard precautions]
    C3[OC3 Tracer medicines in stock]
    C4[OC1 and OC2 Facilities are ready to give basic services]
  end
  G[Goal: people get safe basic care close to home]
  A1 --> O1 --> C1 --> C4
  A2 --> O2 --> C2 --> C4
  O2 --> C3 --> C4
  A3 --> O3 --> O2
  C4 --> G
```

## Assumptions, and how the project tests them

| # | Assumption | What the data can say |
| --- | --- | --- |
| 1 | Kits reach the facility and stay complete | The survey asks if a kit arrived and in what condition. The DQA compares this with the delivery log. |
| 2 | Supervision visits happen as planned | OP2 against its target, and the number of visits facilities report. |
| 3 | Better equipment and supervision raise readiness | The evaluation in [evaluation.md](evaluation.md). |
| 4 | District stores can supply medicines | OC3. The programme does not control the supply chain, so this is the weakest link. |
| 5 | Readiness leads to better care | Not measured here. A readiness survey shows what a facility has, not what patients receive. |

The step from outcomes to the goal is an assumption. This project does not claim to measure it.
