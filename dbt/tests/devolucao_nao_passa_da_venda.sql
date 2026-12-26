select linha_venda from {{ ref('int_devolucao_casada') }} d join {{ ref('int_vendas') }} v on v.linha = d.linha_venda
group by linha_venda, v.quantidade having sum(d.unidades) > v.quantidade
