-- Cancelamento de nota inteira devolve exatamente o que o lançamento manual diz, nem mais nem menos.
select linha_devolucao from {{ ref('int_devolucao_casada') }} d join {{ ref('stg_linhas') }} s on s.linha = d.linha_devolucao
where d.tipo = 'nota inteira' group by linha_devolucao, s.valor having abs(sum(d.valor) + s.valor) > 0.01
