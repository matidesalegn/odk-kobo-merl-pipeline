-- One row per facility and round, with scores, indicator flags and the analysis weight.
with scores as (
    select
        instance_id,
        max(domain_score) filter (where domain = 'amenities') as score_amenities,
        max(domain_score) filter (where domain = 'equipment') as score_equipment,
        max(domain_score) filter (where domain = 'precautions') as score_precautions,
        max(domain_score) filter (where domain = 'diagnostics') as score_diagnostics,
        max(domain_score) filter (where domain = 'medicines') as score_medicines,
        avg(domain_score) as readiness_index,
        bool_or(has_all_items) filter (where domain = 'equipment') as has_all_equipment,
        bool_or(has_all_tracers) filter (where domain = 'medicines') as has_all_tracers
    from {{ ref('int_domain_scores') }}
    group by instance_id
),

flags as (
    select instance_id, count(*) as hfc_flags
    from {{ source('quality', 'hfc_flags') }}
    where source = 'odk_central'
    group by instance_id
)

select
    s.instance_id,
    s.survey_round,
    s.facility_id,
    f.facility_type,
    f.district_code,
    f.region,
    f.arm,
    f.stratum,
    f.stratum_frame_n,
    -- The weight covers facilities that did not respond, within their stratum and round.
    f.stratum_frame_n * 1.0 / count(*) over (partition by s.survey_round, f.stratum) as analysis_weight,
    s.enumerator_id,
    s.visited_on,
    s.duration_minutes,
    s.form_version,
    c.score_amenities,
    c.score_equipment,
    c.score_precautions,
    c.score_diagnostics,
    c.score_medicines,
    c.readiness_index,
    c.readiness_index >= 70 as is_ready,
    c.has_all_tracers,
    c.has_all_equipment,
    s.supervision_visits_last_quarter,
    s.kit_received,
    s.kit_condition,
    coalesce(g.hfc_flags, 0) as hfc_flags
from {{ ref('stg_submissions') }} as s
inner join {{ ref('stg_facility_sample') }} as f using (facility_id)
inner join scores as c using (instance_id)
left join flags as g using (instance_id)
