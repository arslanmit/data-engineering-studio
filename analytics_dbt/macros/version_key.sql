{% macro version_key(player_id, valid_from) -%}
  md5(cast({{ player_id }} as varchar) || '|' || cast({{ valid_from }} as varchar))
{%- endmacro %}
