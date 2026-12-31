{% macro day_of(moment) -%}
    {#- This names UTC and does not give the UTC day. The words "at time zone" turn a time without a zone into a moment,
        and a cast to a date asks the session on which day of its own zone that moment falls. -#}
    cast({{ moment }} at time zone 'UTC' as date)
{%- endmacro %}
