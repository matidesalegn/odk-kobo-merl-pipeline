-- Score of each readiness domain: the share of its items that are present, 0 to 100.
with present as (
    {{ answers(ref('stg_submissions'), 'amenities', 'amenities') }}
    union all {{ answers(ref('stg_submissions'), 'equipment_functional', 'equipment') }}
    union all {{ answers(ref('stg_submissions'), 'precautions', 'precautions') }}
    union all {{ answers(ref('stg_submissions'), 'diagnostics', 'diagnostics') }}
    union all {{ answers(ref('stg_submissions'), 'medicines', 'medicines') }}
),

expected as (
    select s.instance_id, i.domain, i.item, i.is_tracer
    from {{ ref('stg_submissions') }} as s
    cross join {{ source('reference', 'readiness_items') }} as i
)

select
    e.instance_id,
    e.domain,
    100.0 * count(distinct p.item) / count(distinct e.item) as domain_score,
    count(distinct p.item) = count(distinct e.item) as has_all_items,
    count(distinct case when e.is_tracer then p.item end) = count(distinct case when e.is_tracer then e.item end)
        and bool_or(e.is_tracer) as has_all_tracers
from expected as e
left join present as p using (instance_id, domain, item)
group by all
