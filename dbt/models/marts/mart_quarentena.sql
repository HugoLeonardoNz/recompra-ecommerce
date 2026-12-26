select coalesce(quarentena, case when cliente is null then 'sem cliente' else 'cliente conhecido' end) as destino,
    count(*) as linhas, sum(valor) as valor, sum(valor) filter (where quantidade > 0) as vendido
from {{ ref('stg_linhas') }} group by 1
