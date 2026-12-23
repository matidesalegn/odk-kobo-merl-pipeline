select * from {{ ref('fct_facility_round') }}
where abs(readiness_index - (score_amenities + score_equipment + score_precautions + score_diagnostics + score_medicines) / 5) > 0.000001
