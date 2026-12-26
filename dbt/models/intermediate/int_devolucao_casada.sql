-- Cada devolução volta para a venda de onde saiu. A base não traz essa ligação:
-- só cliente, produto, quantidade e data.
-- Método: por cliente × produto, vendas e devoluções viram intervalos de unidades
-- acumuladas; onde os intervalos se cruzam, aquelas unidades se casam (primeira que
-- entra, primeira que sai). Par em que a venda é posterior à devolução não vale.
with v as (
    select linha, cliente, produto, emitida_em, preco, quantidade,
        sum(quantidade) over w - quantidade as de, sum(quantidade) over w as ate
    from {{ ref('int_vendas') }} where cliente is not null
    window w as (partition by cliente, produto order by emitida_em, linha rows unbounded preceding)
),
d as (
    select linha, cliente, produto, emitida_em, -quantidade as quantidade,
        sum(-quantidade) over w + quantidade as de, sum(-quantidade) over w as ate
    from {{ ref('stg_linhas') }} where quarentena is null and quantidade < 0 and cliente is not null
    window w as (partition by cliente, produto order by emitida_em, linha rows unbounded preceding)
)
select d.linha as linha_devolucao, v.linha as linha_venda, d.cliente, d.produto,
    v.emitida_em as vendida_em, d.emitida_em as devolvida_em,
    least(v.ate, d.ate) - greatest(v.de, d.de) as unidades,
    (least(v.ate, d.ate) - greatest(v.de, d.de)) * v.preco as valor
from d join v on v.cliente = d.cliente and v.produto = d.produto
    and v.de < d.ate and d.de < v.ate and v.emitida_em <= d.emitida_em
