-- A cell with fewer than 5 facilities must never show an estimate or an interval.
select * from {{ ref('mart_indicator_estimates') }}
where n < {{ var('minimum_cell') }} and (estimate is not null or standard_error is not null or margin_of_error is not null)
