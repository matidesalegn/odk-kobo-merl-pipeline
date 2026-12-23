select survey_round, standard, metric, label, value, unit, target, direction, met
from {{ source('quality', 'dqa') }}
