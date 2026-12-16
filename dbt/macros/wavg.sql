{#- Ley ponderada por largo: los nulos de la ley salen del numerador y del denominador.
    Denominador 0 (sin datos) → NULL. -#}
{% macro wavg(value, weight='length_m') -%}
    sum({{ value }} * {{ weight }}) filter (where {{ value }} is not null)
    / nullif(sum({{ weight }}) filter (where {{ value }} is not null), 0)
{%- endmacro %}

{#- % de metros con Au bajo el límite de detección, sobre los metros con Au medido. -#}
{% macro censored_pct(weight='length_m') -%}
    100.0 * coalesce(sum({{ weight }}) filter (where au_below_dl), 0)
    / nullif(sum({{ weight }}) filter (where au_ppb is not null), 0)
{%- endmacro %}
