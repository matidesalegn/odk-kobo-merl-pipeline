-- Did the enumerators who were flagged at baseline improve by the endline?
with rates as (
    select enumerator_id, survey_round, sum(submissions) as submissions, sum(flagged_submissions) as flagged,
        100.0 * sum(flagged_submissions) / sum(submissions) as flag_rate
    from {{ ref('mart_hfc_daily') }}
    group by all
)

select
    r.*,
    coalesce(b.flag_rate >= 100 * {{ env_var('MERL_RETRAINING_RATE') }}, false) as retrained_after_baseline
from rates as r
left join rates as b on r.enumerator_id = b.enumerator_id and b.survey_round = 'baseline'
