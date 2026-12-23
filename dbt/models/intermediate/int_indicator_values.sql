-- Outcome indicators as numbers per facility and round. The list comes from config/indicators.yaml.
{% set outcomes = [('OC1', 'readiness_index'), ('OC2', '100.0 * is_ready::int'), ('OC3', '100.0 * has_all_tracers::int'), ('OC4', '100.0 * has_all_equipment::int')] %}
{% for code, expression in outcomes %}
select
    '{{ code }}' as indicator_code, survey_round, facility_id, arm, region, district_code, facility_type,
    stratum, stratum_frame_n, analysis_weight, {{ expression }} as value
from {{ ref('fct_facility_round') }}
{% if not loop.last %}union all{% endif %}
{% endfor %}
