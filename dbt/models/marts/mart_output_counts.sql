-- Output indicators are counts, by round, region and district.
with assessed as (
    select 'OP1' as indicator_code, survey_round, region, district_code, count(distinct facility_id) as value
    from {{ ref('fct_facility_round') }}
    group by all
),

activity as (
    select
        case l.activity when 'supervision_visit' then 'OP2' else 'OP3' end as indicator_code,
        'endline' as survey_round,
        f.region,
        f.district_code,
        count(*) as value
    from {{ source('reference', 'programme_log') }} as l
    inner join {{ source('reference', 'sampling_frame') }} as f using (facility_id)
    -- Programme results are reported with the endline, once that round has started.
    where exists (select 1 from {{ ref('fct_facility_round') }} where survey_round = 'endline')
    group by all
)

select * from assessed
union all
select * from activity
