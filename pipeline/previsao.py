"""Ajusta o modelo até o corte e confronta com os 6 meses que ele não viu."""
from __future__ import annotations

from datetime import date

import duckdb
import numpy as np

from . import config
from . import modelo as M

# Devolução feita depois do corte ainda não existia no dia da previsão: o histórico
# desconta só as anteriores. O que aconteceu de fato, na prova, desconta todas.
CLIENTES = """
with dev as (
    select linha_venda, sum(valor) filter (where devolvida_em < $corte) as ate_corte, sum(valor) as total
    from int_devolucao_casada group by 1
),
dias as (
    select cliente, emitida_em::date as dia, sum(valor - coalesce(ate_corte, 0)) as visto, sum(valor - coalesce(total, 0)) as final
    from int_vendas left join dev on linha_venda = linha where cliente is not null group by all
),
h as (select cliente, count(*) as n, min(dia) as primeira, max(dia) as ultima, sum(visto) as gasto
      from dias where dia < $corte and visto > 0.01 group by 1),
f as (select cliente, count(*) as compras, sum(final) as receita from dias where dia >= $corte and dia < $fim and final > 0.01 group by 1)
select n, date_diff('day', primeira, ultima) / 7.0, date_diff('day', primeira, $corte) / 7.0, gasto,
    coalesce(compras, 0), coalesce(receita, 0)
from h left join f using (cliente) order by cliente
"""


def prever(con: duckdb.DuckDBPyConnection) -> dict:
    corte, fim = date.fromisoformat(config.CORTE), date.fromisoformat(config.FIM)
    d = np.array(con.execute(CLIENTES, {"corte": corte, "fim": fim}).fetchall(), dtype=float)
    n, tx, T, gasto, compras, receita = d.T
    x, media, semanas = n - 1, gasto / n, (fim - corte).days / 7

    p = M.ajustar_bgnbd(x, tx, T)
    g = M.ajustar_gamagama(n, media)
    esperadas = M.compras_esperadas(p, x, tx, T, semanas)
    valor = esperadas * M.valor_esperado(g, n, media)

    curvas = {
        "modelo": M.captura(valor, receita),
        "gasto": M.captura(gasto, receita),
        "recencia": M.captura(tx - T, receita),
        "perfeita": M.captura(receita, receita),
    }
    passos = sorted({*range(0, len(n), 20), len(n)})

    # Calibração: dez grupos de tamanho igual, do que menos ao que mais deve comprar.
    grupos = np.array_split(np.argsort(esperadas, kind="stable"), 10)
    return {
        "resumo": {
            "clientes": len(n), "voltaram": int((compras > 0).sum()), "semanas": round(semanas, 1),
            "compras_previstas": round(float(esperadas.sum())), "compras_reais": int(compras.sum()),
            "receita_prevista": round(float(valor.sum())), "receita_real": round(float(receita.sum())),
            "erro_medio_modelo": round(float(np.abs(esperadas - compras).mean()), 3),
            "erro_medio_ritmo": round(float(np.abs(n / np.maximum(T, 1) * semanas - compras).mean()), 3),
        },
        "parametros": {"r": p.r, "alfa": p.alfa, "a": p.a, "b": p.b},
        "captura": {"n": passos, **{k: [round(float(c[i]), 4) for i in passos] for k, c in curvas.items()}},
        "calibracao": {
            "previsto": [round(float(esperadas[i].mean()), 3) for i in grupos],
            "real": [round(float(compras[i].mean()), 3) for i in grupos],
        },
    }
