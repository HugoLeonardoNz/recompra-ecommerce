select * from (select (select count(*) from {{ ref('stg_linhas') }}) as entrou, (select sum(linhas) from {{ ref('mart_quarentena') }}) as saiu)
where entrou <> saiu
