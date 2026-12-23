-- Submissions and flags by field day and enumerator, the numbers behind the daily HFC report.
select
    s.survey_round,
    cast(s.started_at as date) as field_day,
    s.enumerator_id,
    count(distinct s.instance_id) as submissions,
    count(distinct f.instance_id) as flagged_submissions,
    {% for check in ['duplicate', 'speeder', 'out_of_range', 'gps_outside', 'logic_break', 'late_edit'] %}
    count(distinct f.instance_id) filter (where f.check_name = '{{ check }}') as {{ check }}{% if not loop.last %},{% endif %}
    {% endfor %}
from {{ source('silver', 'submissions') }} as s
left join {{ source('quality', 'hfc_flags') }} as f using (source, instance_id)
where s.deleted_at is null and s.source = 'odk_central'
group by all
