{% macro in_range() -%}
    load between {{ var('first_load') }} and {{ var('last_load') }}
{%- endmacro %}

{#- An incremental strategy: remove everything about the players with news, then insert what is true now.
    A merge and delete+insert only remove a row that has a successor. A withdrawn award has none. -#}
{% macro get_incremental_replace_players_sql(arguments) -%}
    {%- set columns = arguments.dest_columns | map(attribute='quoted') | join(', ') -%}
    delete from {{ arguments.target_relation }}
    where player in (select player from {{ ref('news') }});

    insert into {{ arguments.target_relation }} ({{ columns }})
    select {{ columns }} from {{ arguments.temp_relation }}
{%- endmacro %}
