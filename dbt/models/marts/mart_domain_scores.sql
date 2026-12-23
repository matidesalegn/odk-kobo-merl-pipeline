-- Weighted mean of each readiness domain by round, group, district and facility type.
{% set domains = ['amenities', 'equipment', 'precautions', 'diagnostics', 'medicines'] %}
with long as (
    {% for d in domains %}
    select survey_round, arm, region, district_code, facility_type, analysis_weight, '{{ d }}' as domain, score_{{ d }} as score
    from {{ ref('fct_facility_round') }}
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select
    survey_round, arm, region, district_code, facility_type, domain,
    count(*) as n,
    case when count(*) >= {{ var('minimum_cell') }} then sum(analysis_weight * score) / sum(analysis_weight) end as mean_score,
    count(*) < {{ var('minimum_cell') }} as is_suppressed
from long
group by all
