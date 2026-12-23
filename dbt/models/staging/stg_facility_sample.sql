select facility_id, facility_type, district_code, region, arm, stratum, stratum_frame_n, stratum_sample_n, design_weight
from {{ source('reference', 'facility_sample') }}
