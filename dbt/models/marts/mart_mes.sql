with c as (
    select *, min(dia) filter (where liquido > 0) over (partition by cliente) as primeira from {{ ref('int_compras') }}
)
select date_trunc('month', dia)::date as mes, sum(bruto) as bruto, sum(devolvido) as devolvido, sum(liquido) as liquido,
    coalesce(sum(liquido) filter (where date_trunc('month', dia) = date_trunc('month', primeira)), 0) as de_novos,
    count(distinct cliente) filter (where liquido > 0) as clientes
from c group by 1
