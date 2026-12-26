-- Uma compra = cliente × dia, líquida do que foi devolvido depois.
-- Pedido inteiro cancelado fica com líquido zero e não conta como compra.
with dev as (select linha_venda, sum(valor) as devolvido from {{ ref('int_devolucao_casada') }} group by 1)
select cliente, emitida_em::date as dia, any_value(pais) as pais,
    sum(valor) as bruto, coalesce(sum(devolvido), 0) as devolvido, bruto - coalesce(sum(devolvido), 0) as liquido
from {{ ref('int_vendas') }} left join dev on linha_venda = linha
where cliente is not null group by all
