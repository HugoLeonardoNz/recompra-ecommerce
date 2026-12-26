-- Uma linha por item de nota, já com o destino decidido. Nada é apagado em silêncio:
-- o que não entra na conta sai com o motivo escrito em `quarentena`.
with bruto as (
    select linha, aba, trim(Invoice) as nota, upper(trim(StockCode)) as produto, trim(Description) as descricao,
        Quantity::double::bigint as quantidade, Price::double as preco,
        timestamp '1899-12-30' + to_seconds(round(InvoiceDate::double * 86400)::bigint) as emitida_em,
        "Customer ID"::double::int as cliente, trim(Country) as pais
    from read_parquet('{{ env_var("RC_BRONZE", "../data/bronze/notas.parquet") }}')
),
-- As duas abas da planilha repetem os primeiros dias de dezembro de 2010.
-- Vale a primeira aba até onde ela vai; DISTINCT apagaria item legítimo repetido na mesma nota.
fim_primeira as (select max(emitida_em) as ate from bruto where aba = 'Year 2009-2010')
select b.*, quantidade * preco as valor,
    case
        when aba = 'Year 2010-2011' and emitida_em <= ate then 'aba repetida'
        when not regexp_matches(produto, '^([0-9]{5}|DCGS)') then 'não é produto'
        when preco <= 0 then 'sem preço'
        when quantidade < 0 and nota not like 'C%' then 'ajuste de estoque'
        when quantidade > 0 and nota like 'C%' then 'cancelamento positivo'
    end as quarentena
from bruto b cross join fim_primeira
