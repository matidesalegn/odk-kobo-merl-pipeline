-- In each round the weights of a stratum add up to its size in the sampling frame.
select survey_round, stratum, sum(analysis_weight) as weighted, any_value(stratum_frame_n) as frame_n
from {{ ref('fct_facility_round') }}
group by all
having abs(sum(analysis_weight) - any_value(stratum_frame_n)) > 0.001
