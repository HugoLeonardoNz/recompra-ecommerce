-- A regra "vale a primeira aba" só é segura se o trecho repetido for igual nas duas.
with p as (select nota, produto, quantidade, preco, emitida_em, count(*) n from {{ ref('stg_linhas') }}
           where aba = 'Year 2009-2010' and emitida_em >= '2010-12-01' group by all),
s as (select nota, produto, quantidade, preco, emitida_em, count(*) n from {{ ref('stg_linhas') }} where quarentena = 'aba repetida' group by all)
(select * from p except select * from s) union all (select * from s except select * from p)
