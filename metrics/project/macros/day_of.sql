{% macro day_of(moment) -%}
    {#- The times of the warehouse are UTC and carry no zone. So this is the UTC day, whoever asks. -#}
    cast({{ moment }} as date)
{%- endmacro %}
