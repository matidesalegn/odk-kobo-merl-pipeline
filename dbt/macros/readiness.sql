{# Items of a select_multiple answer as rows. "none" and unknown codes fall out in the join to the item list. #}
{% macro answers(relation, column, domain) %}
    select instance_id, '{{ domain }}' as domain, unnest(string_split({{ column }}, ' ')) as item
    from {{ relation }}
{% endmacro %}
