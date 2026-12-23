-- Live, consented survey records from ODK Central. The first visit counts when a facility was visited twice.
select
    instance_id,
    survey_round,
    enumerator_id,
    facility_id,
    form_version,
    cast(started_at as date) as visited_on,
    date_diff('second', started_at, ended_at) / 60.0 as duration_minutes,
    amenities,
    equipment_functional,
    precautions,
    diagnostics,
    medicines,
    catchment_population,
    outpatient_visits_last_month,
    supervision_visits_last_quarter,
    kit_received,
    kit_condition,
    readiness_index_device,
    review_state
from {{ source('silver', 'submissions') }}
where deleted_at is null and consent = 'yes' and source = 'odk_central'
qualify row_number() over (partition by facility_id, survey_round order by started_at, submitted_at, instance_id) = 1
