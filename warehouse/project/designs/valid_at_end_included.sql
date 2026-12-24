{% macro valid_at(moment, version) -%}
    {{ moment }} between {{ version }}.valid_from and {{ version }}.valid_to
{%- endmacro %}
