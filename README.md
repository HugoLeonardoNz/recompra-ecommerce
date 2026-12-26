# Quem volta a comprar

![ci](https://github.com/HugoLeonardoNz/recompra-ecommerce/actions/workflows/ci.yml/badge.svg)

Previsão de recompra sobre 1.067.371 linhas de venda reais de uma loja online. O modelo aprende até 9 de junho de 2011 e é conferido contra os seis meses seguintes, que ele nunca viu.

Painel: **[hugonazario.com/recompra](https://hugonazario.com/recompra/)** · Autor: **Hugo Nazário**

[![Painel](docs/painel.png)](https://hugonazario.com/recompra/)

| Resultado nos seis meses escondidos | Previsto | Aconteceu |
|---|---:|---:|
| Compras | 7.584 | 7.736 |
| Receita | £ 3,60 mi | £ 4,29 mi |

| Parte da receita futura numa lista de 500 clientes (10% da base) | |
|---|---:|
| Lista perfeita, olhando o futuro | 71,1% |
| **Modelo** | **63,6%** |
| Quem mais gastou até ali | 62,7% |
| Quem comprou por último | 42,4% |

Para só montar a lista, ordenar por gasto quase empata. O modelo se paga em duas outras perguntas: quantas compras vêm pela frente (erro médio de 1,04 compra por cliente, contra 1,68 de supor que o ritmo continua) e a partir de quantas semanas de silêncio um cliente preocupa.

## Caminho do dado

```
UCI (planilha com duas abas)
   │  confere o SHA-256 do arquivo; se a fonte mudar, a carga para
   ▼
bronze    Parquet como veio, com a aba e a linha de origem
   ▼
dbt + DuckDB
   staging        tipos e motivo de quarentena por linha
   intermediate   vendas · devolução casada com a venda de origem
   marts          mês, coorte, quarentena, devoluções
   ▼
pipeline/modelo.py    BG/NBD e Gama-Gama, em numpy e scipy
pipeline/previsao.py  corte no tempo, previsão, comparação com três listas
   ▼
saida/recompra.json (21 KB) ──► site estático
```

## O que foi difícil

**As duas abas se repetem.** As duas trazem os primeiros dias de dezembro de 2010: 22.523 linhas em dobro. Tirar toda linha igual seria outro erro, porque a mesma nota pode ter o mesmo item duas vezes. Sai só o que se repete entre abas.

**Devolução não diz de qual venda veio.** `int_devolucao_casada` refaz a ligação por cliente, produto e ordem de chegada, com intervalos acumulados: a unidade devolvida consome a venda aberta mais antiga. Casam 97% das unidades. Isso importa: dois pedidos cancelados em 12 e 16 minutos somam £ 246 mil.

**Cancelamento que não diz nem o produto.** A maior venda líquida da base, £ 38.970 em cestas de piquenique, tinha sido cancelada três minutos depois com o código genérico `M`. O casamento por produto não via. Agora, lançamento manual com valor igual ao centavo ao de uma nota do mesmo cliente cancela a nota inteira, desde que não haja recobrança: 18 notas, £ 55,5 mil.

**O futuro vaza fácil.** No dia do corte, uma compra que só foi devolvida depois ainda era uma compra. O histórico que o modelo recebe desconta apenas as devoluções feitas até ali.

**O modelo foi escrito do zero.** O BG/NBD separa quem compra pouco de quem parou de comprar. O teste principal gera 12 mil clientes com parâmetros conhecidos e confere se o ajuste os recupera.

## Auditoria

[`auditoria.py`](auditoria.py) refaz os números publicados a partir da bronze, sem dbt e sem usar `modelo.py`: devoluções casadas unidade a unidade numa fila, e a previsão conferida por simulação de clientes, sem a fórmula fechada (7.588 contra 7.584). São **21 conferências, todas batendo**.

```bash
python auditoria.py
```

## Limites

- A receita ficou 16% abaixo: o período escondido inclui a temporada de Natal, e o modelo não conhece estação do ano.
- Outros créditos manuais, sem nota que feche com o valor, ficam fora: não dá para saber o que devolvem.
- 227.214 linhas não têm cliente e ficam fora da análise.
- A primeira coorte (dez/2009) mistura clientes antigos, porque a base começa ali.
- É uma base histórica, e muitos clientes são revendedores. Os números descrevem esta loja, não o varejo.

## Rodar

```bash
python -m venv .venv && .venv/Scripts/activate      # Linux/mac: source .venv/bin/activate
pip install -r requirements.txt
python -m pipeline
python -m pytest -q
```

Fonte: Chen, D. (2012). [Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii), UCI Machine Learning Repository. Licença CC BY 4.0.
