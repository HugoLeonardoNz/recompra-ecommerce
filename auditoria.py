"""Refaz os números publicados por outro caminho e compara.

    python auditoria.py

Lê só a bronze e o JSON que vai para o site. Não usa dbt, nem o warehouse, nem
pipeline/modelo.py: as contas são refeitas em Python puro, e a previsão é conferida por
simulação dos parâmetros publicados, sem a fórmula fechada. Sai com código 1 se algo não bater.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import numpy as np

RAIZ = Path(__file__).resolve().parent
PUB = json.loads((RAIZ / "saida" / "recompra.json").read_text(encoding="utf-8"))
CORTE, FIM = date.fromisoformat(PUB["meta"]["corte"]), date.fromisoformat(PUB["meta"]["fim"])
RES: list[dict] = []


def confere(item: str, publicado: float, refeito: float, folga: float = 0.0) -> None:
    ok = abs(publicado - refeito) <= folga + 1e-9
    RES.append({"item": item, "publicado": publicado, "refeito": round(float(refeito), 4), "folga": folga, "ok": bool(ok)})


def carregar() -> list[dict]:
    r = duckdb.sql(f"""select linha, Invoice, StockCode, Quantity, InvoiceDate, Price, "Customer ID", aba
        from read_parquet('{(RAIZ / 'data/bronze/notas.parquet').as_posix()}') order by linha""").fetchall()  # noqa: S608 caminho e colunas fixos no código, sem entrada externa
    base = datetime(1899, 12, 30)
    return [{"linha": a, "nota": b.strip(), "prod": c.strip().upper(), "q": int(float(d)), "t": base + timedelta(seconds=round(float(e) * 86400)),
             "p": float(f), "cli": int(float(g)) if g not in (None, "") else None, "aba": h} for a, b, c, d, e, f, g, h in r]


def separar(ls: list[dict]) -> tuple[list, list, list, dict]:
    fim1 = max(x["t"] for x in ls if x["aba"] == "Year 2009-2010")
    vendas, devol, manual, conta = [], [], [], defaultdict(int)
    for x in ls:
        c = x["nota"].startswith("C")
        if x["aba"] == "Year 2010-2011" and x["t"] <= fim1:
            conta["aba repetida"] += 1
        elif not re.match(r"[0-9]{5}|DCGS", x["prod"]):
            conta["não é produto"] += 1
            if x["prod"] == "M" and x["cli"]:
                manual.append(x)
        elif x["p"] <= 0:
            conta["sem preço"] += 1
        elif (x["q"] < 0) != c:
            conta["estranha"] += 1
        else:
            conta["cliente conhecido" if x["cli"] else "sem cliente"] += 1
            if x["cli"]:
                (devol if c else vendas).append(x)
    return vendas, devol, manual, conta


def casar(vendas: list, devol: list, manual: list) -> tuple[dict, int, int]:
    """Fila por cliente e produto, unidade a unidade. O pipeline faz com intervalos em SQL."""
    filas: dict = defaultdict(list)
    for v in vendas:
        for _ in range(v["q"]):
            filas[v["cli"], v["prod"]].append(v)
    por_chave: dict = defaultdict(list)
    for d in devol:
        por_chave[d["cli"], d["prod"]].append(d)
    pares, unidades = defaultdict(lambda: defaultdict(float)), 0
    for k, ds in por_chave.items():
        fila = sorted(filas.get(k, []), key=lambda v: (v["t"], v["linha"]))
        i = 0
        for d in sorted(ds, key=lambda d: (d["t"], d["linha"])):
            for _ in range(-d["q"]):
                if i < len(fila) and fila[i]["t"] <= d["t"]:
                    pares[fila[i]["linha"]][d["t"]] += fila[i]["p"]
                    unidades += 1
                i += 1
    # Notas inteiras canceladas com o código Manual.
    notas: dict = defaultdict(list)
    for v in vendas:
        notas[v["cli"], v["nota"]].append(v)
    livres = [(cli, n, min(v["t"] for v in vs), sum(v["q"] * v["p"] for v in vs), vs) for (cli, n), vs in notas.items()
              if not any(v["linha"] in pares for v in vs)]
    cobrado = {(m["cli"], round(m["q"] * m["p"], 2)) for m in manual if m["q"] > 0}
    usadas, canceladas = set(), 0
    for m in sorted((m for m in manual if m["q"] < 0 and m["p"] > 0), key=lambda m: (m["t"], m["linha"])):
        alvo = round(-m["q"] * m["p"], 2)
        c = [n for n in livres if n[0] == m["cli"] and abs(n[3] - alvo) < 0.005 and n[2] <= m["t"]]
        if not c or (m["cli"], alvo) in cobrado:
            continue
        n = max(c, key=lambda n: n[2])
        if n[1] in usadas:
            continue
        usadas.add(n[1])
        canceladas += 1
        for v in n[4]:
            pares[v["linha"]][m["t"]] += v["q"] * v["p"]
    return pares, unidades, canceladas


def simular(q: dict, x: np.ndarray, tx: np.ndarray, T: np.ndarray, t: float, vezes: int = 300) -> float:
    """Total de compras futuras sorteando clientes da posteriori, sem fórmula fechada."""
    rng = np.random.default_rng(7)
    r, alfa, a, b = q["r"], q["alfa"], q["a"], q["b"]
    vivo = np.where(x > 0, 1 / (1 + a / (b + np.maximum(x, 1) - 1) * ((alfa + T) / (alfa + tx)) ** (r + x)), 1.0)
    total = 0.0
    for _ in range(vezes):
        ativo = rng.random(len(x)) < vivo
        ritmo = rng.gamma(r + x, 1 / (alfa + T))
        sai = rng.beta(a, b + x)
        # Compras possíveis em t; a cada uma o cliente pode parar. Número até parar: geométrica.
        n = np.minimum(rng.poisson(ritmo * t), rng.geometric(np.clip(sai, 1e-12, 1)))
        total += n[ativo].sum()
    return total / vezes


def main() -> int:
    ls = carregar()
    vendas, devol, manual, conta = separar(ls)
    q = dict(zip(PUB["quarentena"]["destino"], PUB["quarentena"]["linhas"], strict=True))
    for k in ("aba repetida", "não é produto", "sem preço", "sem cliente", "cliente conhecido"):
        confere(f"linhas: {k}", q[k], conta[k])
    confere("linhas: soma de tudo", sum(q.values()), len(ls))

    pares, unidades, canceladas = casar(vendas, devol, manual)
    confere("unidades devolvidas casadas", PUB["meta"]["devolucoes_casadas"], unidades / -sum(d["q"] for d in devol), 0.0001)
    confere("notas inteiras canceladas", PUB["meta"]["notas_canceladas"], canceladas)

    dia_final, dia_visto = defaultdict(float), defaultdict(float)
    for v in vendas:
        k, bruto, ds = (v["cli"], v["t"].date()), v["q"] * v["p"], pares.get(v["linha"], {})
        dia_final[k] += bruto - sum(ds.values())
        dia_visto[k] += bruto - sum(s for t, s in ds.items() if t.date() < CORTE)

    liquido, novos = defaultdict(float), defaultdict(float)
    primeira: dict = {}
    for (cli, dia), v in dia_final.items():
        if v > 0.005:
            primeira[cli] = min(primeira.get(cli, dia), dia)
    coorte = defaultdict(lambda: [set(), 0.0])
    for (cli, dia), v in dia_final.items():
        mes = f"{dia:%Y-%m}"
        liquido[mes] += v
        if v > 0.005:
            p = primeira[cli]
            if f"{p:%Y-%m}" == mes:
                novos[mes] += v
            c = coorte[f"{p:%Y-%m}", (dia.year - p.year) * 12 + dia.month - p.month]
            c[0].add(cli)
            c[1] += v
    m = PUB["mes"]
    confere("meses: maior diferença na receita (£)", 0, max(abs(a - liquido[k]) for k, a in zip(m["mes"], m["liquido"], strict=True)), 1)
    confere("meses: maior diferença em clientes novos (£)", 0, max(abs(a - novos[k]) for k, a in zip(m["mes"], m["de_novos"], strict=True)), 1)
    c = PUB["coorte"]
    confere("safras: células com clientes diferentes", 0, sum(len(coorte[a, i][0]) != n for a, i, n in zip(c["coorte"], c["idade"], c["voltaram"], strict=True)))
    confere("safras: maior diferença na receita (£)", 0, max(abs(coorte[a, i][1] - n) for a, i, n in zip(c["coorte"], c["idade"], c["receita"], strict=True)), 1)

    h, f = defaultdict(list), defaultdict(list)
    for (cli, dia), v in dia_visto.items():
        if dia < CORTE and v > 0.01:
            h[cli].append((dia, v))
    for (cli, dia), v in dia_final.items():
        if CORTE <= dia < FIM and v > 0.01:
            f[cli].append(v)
    ids = sorted(h)
    n = np.array([len(h[i]) for i in ids], float)
    tx = np.array([(max(d for d, _ in h[i]) - min(d for d, _ in h[i])).days / 7 for i in ids])
    T = np.array([(CORTE - min(d for d, _ in h[i])).days / 7 for i in ids])
    gasto = np.array([sum(v for _, v in h[i]) for i in ids])
    compras, receita = np.array([len(f[i]) for i in ids], float), np.array([sum(f[i]) for i in ids])
    r, sem = PUB["previsao"]["resumo"], (FIM - CORTE).days / 7
    confere("previsão: clientes na base", r["clientes"], len(ids))
    confere("previsão: clientes que voltaram", r["voltaram"], (compras > 0).sum())
    confere("previsão: compras que aconteceram", r["compras_reais"], compras.sum())
    confere("previsão: receita que aconteceu (£)", r["receita_real"], receita.sum(), 1)
    confere("previsão: compras previstas, por simulação", r["compras_previstas"], simular(PUB["previsao"]["parametros"], n - 1, tx, T, sem), 0.02 * r["compras_previstas"])
    confere("comparação: erro de supor o mesmo ritmo", r["erro_medio_ritmo"], np.abs(n / np.maximum(T, 1) * sem - compras).mean(), 0.001)
    cap = PUB["previsao"]["captura"]
    i = cap["n"].index(500)
    for nome, ordem in (("gasto", gasto), ("recencia", tx - T), ("perfeita", receita)):
        confere(f"lista de 500 por {nome}", cap[nome][i], receita[np.argsort(-ordem, kind="stable")][:500].sum() / receita.sum(), 0.0002)
    return fechar()


def fechar() -> int:
    for x in RES:
        print(f"{'ok   ' if x['ok'] else 'FALHA'} {x['item']:<52} publicado {x['publicado']:>14,.4f}   refeito {x['refeito']:>14,.4f}")
    bons = sum(x["ok"] for x in RES)
    print(f"\n{bons} de {len(RES)} conferências bateram")
    (RAIZ / "observabilidade" / "auditoria.json").write_text(json.dumps(
        {"feita_em": date.today().isoformat(), "conferencias": len(RES), "bateram": bons, "itens": RES}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if bons == len(RES) else 1


if __name__ == "__main__":
    sys.exit(main())
