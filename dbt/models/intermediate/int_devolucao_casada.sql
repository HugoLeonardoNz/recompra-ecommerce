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
),
itens as (
select d.linha as linha_devolucao, v.linha as linha_venda, d.cliente, d.produto,
    v.emitida_em as vendida_em, d.emitida_em as devolvida_em,
    least(v.ate, d.ate) - greatest(v.de, d.de) as unidades,
    (least(v.ate, d.ate) - greatest(v.de, d.de)) * v.preco as valor
from d join v on v.cliente = d.cliente and v.produto = d.produto
    and v.de < d.ate and d.de < v.ate and v.emitida_em <= d.emitida_em
),
-- Parte dos cancelamentos sai com o código M (Manual), sem dizer o produto: a venda de
-- £ 38.970 de 10/06/2011 foi cancelada assim, três minutos depois. Casa só quando não há
-- dúvida: mesmo cliente, valor igual ao centavo ao total de uma nota anterior ainda sem
-- devolução, e nenhum lançamento manual cobrando o mesmo valor de volta (refaturamento).
manual as (
    select m.linha, m.cliente, m.emitida_em, -m.valor as valor
    from {{ ref('stg_linhas') }} m
    where m.produto = 'M' and m.quantidade < 0 and m.preco > 0 and m.cliente is not null and m.quarentena = 'não é produto'
      and not exists (select 1 from {{ ref('stg_linhas') }} p where p.cliente = m.cliente and p.produto = 'M'
          and p.quantidade > 0 and abs(p.valor + m.valor) < 0.005)
),
notas as (
    select nota, cliente, min(emitida_em) as emitida_em, sum(valor) as valor
    from {{ ref('int_vendas') }} where cliente is not null
      and nota not in (select nota from {{ ref('int_vendas') }} where linha in (select linha_venda from itens))
    group by all
),
pares as (
    select m.linha, m.emitida_em as devolvida_em, n.nota from manual m join notas n
      on n.cliente = m.cliente and abs(n.valor - m.valor) < 0.005 and n.emitida_em <= m.emitida_em
    -- Uma nota por cancelamento e um cancelamento por nota: vale a mais recente.
    qualify row_number() over (partition by m.linha order by n.emitida_em desc, n.nota) = 1
        and row_number() over (partition by n.nota order by m.emitida_em, m.linha) = 1
)
select *, 'item' as tipo from itens
union all
select p.linha, v.linha, v.cliente, v.produto, v.emitida_em, p.devolvida_em, v.quantidade, v.valor, 'nota inteira'
from pares p join {{ ref('int_vendas') }} v using (nota)
