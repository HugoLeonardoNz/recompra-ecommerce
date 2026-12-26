select linha_devolucao from {{ ref('int_devolucao_casada') }} d join {{ ref('stg_linhas') }} s on s.linha = d.linha_devolucao
where d.tipo = 'item' group by linha_devolucao, s.quantidade having sum(d.unidades) > -s.quantidade
