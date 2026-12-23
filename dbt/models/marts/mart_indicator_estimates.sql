-- Weighted estimates with 95% intervals, by round and disaggregation. Small cells are suppressed.
with grouped as (
    select v.*, d.disaggregation, d.group_value
    from {{ ref('int_indicator_values') }} as v
    cross join lateral (
        values
            ('all', 'all'), ('arm', v.arm), ('region', v.region), ('district', v.district_code),
            ('facility_type', v.facility_type), ('arm_facility_type', v.arm || ':' || v.facility_type),
            ('district_facility_type', v.district_code || ':' || v.facility_type)
    ) as d (disaggregation, group_value)
),

means as (
    select *,
        sum(analysis_weight * value) over w / sum(analysis_weight) over w as estimate,
        sum(analysis_weight) over w as total_weight
    from grouped
    window w as (partition by indicator_code, survey_round, disaggregation, group_value)
),

strata as (
    select
        indicator_code, survey_round, disaggregation, group_value, stratum,
        any_value(estimate) as estimate,
        count(*) as n,
        greatest(1 - count(*) * 1.0 / any_value(stratum_frame_n), 0)
            * count(*) * coalesce(var_samp(analysis_weight * (value - estimate) / total_weight), 0) as variance
    from means
    group by all
),

totals as (
    select
        indicator_code, survey_round, disaggregation, group_value,
        any_value(estimate) as estimate, sum(n)::integer as n, sqrt(sum(variance)) as standard_error,
        (sum(n) - count(*))::integer as degrees_of_freedom
    from strata
    group by all
)

select
    t.indicator_code,
    t.survey_round,
    t.disaggregation,
    t.group_value,
    t.n,
    t.n < {{ var('minimum_cell') }} as is_suppressed,
    case when t.n >= {{ var('minimum_cell') }} then t.estimate end as estimate,
    case when t.n >= {{ var('minimum_cell') }} then t.standard_error end as standard_error,
    case when t.n >= {{ var('minimum_cell') }} then c.t_975 * t.standard_error end as margin_of_error
from totals as t
left join {{ source('reference', 't_critical') }} as c using (degrees_of_freedom)
