select * from (select (select sum(receita) from {{ ref('mart_coorte') }}) as a, (select sum(liquido) from {{ ref('mart_mes') }}) as b)
where abs(a - b) > 1
