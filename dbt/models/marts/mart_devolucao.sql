-- O que a devolução casada corrige: maiores vendas que não existiram.
select v.nota, v.descricao, v.quantidade, v.valor, sum(d.valor) as devolvido,
    min(date_diff('minute', d.vendida_em, d.devolvida_em)) as minutos
from {{ ref('int_devolucao_casada') }} d join {{ ref('int_vendas') }} v on v.linha = d.linha_venda
group by all order by devolvido desc limit 10
