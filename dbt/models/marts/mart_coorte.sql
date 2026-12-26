-- Coorte pelo mês da primeira compra. Quem aparece em dez/2009 pode ser cliente antigo:
-- a base começa ali, então essa coorte é marcada e não entra na média.
with c as (
    select cliente, date_trunc('month', dia)::date as mes, liquido,
        date_trunc('month', min(dia) over (partition by cliente))::date as coorte
    from {{ ref('int_compras') }} where liquido > 0
),
t as (select coorte, count(distinct cliente) as tamanho from c group by 1)
select coorte, date_diff('month', coorte, mes) as idade, tamanho, count(distinct cliente) as voltaram,
    sum(liquido) as receita, coorte = date '2009-12-01' as censurada
from c join t using (coorte) group by all
