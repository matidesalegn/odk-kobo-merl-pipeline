-- Indicator tracking table: baseline, target, actual and achievement for each indicator and round.
with actuals as (
    select indicator_code, survey_round, estimate as actual, margin_of_error, n
    from {{ ref('mart_indicator_estimates') }}
    where disaggregation = 'arm' and group_value = 'intervention'
    union all
    select indicator_code, survey_round, sum(value) as actual, null as margin_of_error, null as n
    from {{ ref('mart_output_counts') }}
    group by all
),

baseline as (
    select a.indicator_code, a.actual as baseline
    from actuals as a
    inner join {{ source('reference', 'indicators') }} as i using (indicator_code)
    where a.survey_round = i.baseline_round
),

grid as (
    select i.*, r.survey_round, r.round_label, r.round_order,
        case r.survey_round when 'baseline' then i.target_baseline else i.target_endline end as target
    from {{ source('reference', 'indicators') }} as i
    cross join {{ source('reference', 'rounds') }} as r
)

select
    g.indicator_code,
    g.indicator_name,
    g.level,
    g.unit,
    g.scope,
    g.survey_round,
    g.round_label,
    g.round_order,
    b.baseline,
    g.target,
    a.actual,
    a.margin_of_error,
    a.n,
    100.0 * a.actual / g.target as achievement_pct,
    -- For outcomes, the share of the planned change that happened is a fairer reading than actual over target.
    case when g.level = 'Outcome' and g.survey_round = 'endline'
        then 100.0 * (a.actual - b.baseline) / nullif(g.target - b.baseline, 0) end as planned_change_pct,
    case
        when g.target is null or a.actual is null then 'No target'
        when a.actual >= g.target then 'Met'
        when a.actual >= 0.9 * g.target then 'Close'
        else 'Not met'
    end as status
from grid as g
left join actuals as a using (indicator_code, survey_round)
left join baseline as b using (indicator_code)
where a.actual is not null
