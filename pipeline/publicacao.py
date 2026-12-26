"""Marts + previsão → um JSON que o site lê. Só roda depois de o dbt passar inteiro."""
from __future__ import annotations

import json
import os

import duckdb

from . import config
from .previsao import prever

CONSULTAS = {
    "mes": """select strftime(mes, '%Y-%m') as mes, round(bruto) as bruto, round(devolvido) as devolvido, round(liquido) as liquido,
        round(de_novos) as de_novos, clientes from mart_mes order by 1""",
    "coorte": """select strftime(coorte, '%Y-%m') as coorte, idade, tamanho, voltaram, round(receita) as receita, censurada
        from mart_coorte order by 1, 2""",
    "quarentena": "select destino, linhas, round(coalesce(vendido, 0)) as vendido from mart_quarentena order by linhas desc",
    "devolucao": "select nota, descricao, quantidade, round(valor) as valor, round(devolvido) as devolvido, minutos from mart_devolucao order by devolvido desc limit 3",
}


def publicar() -> dict:
    con = duckdb.connect(str(config.WAREHOUSE), read_only=True)
    try:
        saida: dict = {}
        for nome, sql in CONSULTAS.items():
            r = con.execute(sql)
            nomes = [d[0] for d in r.description]
            linhas = r.fetchall()
            saida[nome] = {n: [linha[i] for linha in linhas] for i, n in enumerate(nomes)}
        saida["previsao"] = prever(con)
        un = con.execute("""select (select sum(unidades) from int_devolucao_casada where tipo = 'item')::double
            / (select sum(-quantidade) from stg_linhas where quarentena is null and quantidade < 0 and cliente is not null)""").fetchone()[0]
        notas, valor_notas = con.execute("""select count(distinct linha_devolucao), coalesce(sum(valor), 0)
            from int_devolucao_casada where tipo = 'nota inteira'""").fetchone()
        saida["meta"] = {"corte": config.CORTE, "fim": config.FIM, "devolucoes_casadas": round(un, 4),
                         "notas_canceladas": notas, "valor_notas_canceladas": round(valor_notas)}
    finally:
        con.close()
    config.SAIDA.mkdir(exist_ok=True)
    tmp = config.SAIDA / "recompra.tmp"
    tmp.write_text(json.dumps(saida, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    os.replace(tmp, config.SAIDA / "recompra.json")
    return saida["previsao"]["resumo"]
