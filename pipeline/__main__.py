"""Uma execução do pipeline: ingestão → dbt build → previsão e publicação.

    python -m pipeline            # usa a base já baixada
    python -m pipeline --forcar   # baixa de novo
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess  # noqa: S404 roda só o dbt, com argumentos fixos
import sys
import time
import traceback
import uuid
from datetime import datetime, timezone

from . import config
from .ingestao import ingerir
from .publicacao import publicar

HISTORICO_MAXIMO = 200


def _rodar_dbt() -> dict:
    """`dbt build` em processo separado; o resultado vem do run_results.json.

    Processo separado porque o adaptador do DuckDB mantém o arquivo do banco
    aberto até o processo acabar, e a publicação precisa abri-lo depois.
    """
    projeto = config.RAIZ / "dbt"
    env = {
        **os.environ,
        "RC_BRONZE": config.BRONZE.as_posix(),
        "RC_WAREHOUSE": config.WAREHOUSE.as_posix(),
    }
    proc = subprocess.run(
        [sys.executable, "-m", "dbt.cli.main", "build",
         "--project-dir", str(projeto), "--profiles-dir", str(projeto)],
        env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    resultados = projeto / "target" / "run_results.json"
    if not resultados.exists():
        raise RuntimeError(f"dbt não gerou run_results.json: {proc.stdout[-800:]}{proc.stderr[-800:]}")
    dados = json.loads(resultados.read_text(encoding="utf-8"))

    contagem = {"modelos_ok": 0, "testes_ok": 0, "testes_alerta": 0, "testes_falha": 0, "erros": 0}
    problemas = []
    for r in dados["results"]:
        tipo = r["unique_id"].split(".")[0]
        status = r["status"]
        nome = r["unique_id"].split(".")[2]
        if tipo == "test":
            chave = {"pass": "testes_ok", "warn": "testes_alerta", "fail": "testes_falha"}.get(status, "erros")
            contagem[chave] += 1
            if status != "pass":
                problemas.append({"teste": nome, "status": status, "linhas": r.get("failures")})
        elif status == "success":
            contagem["modelos_ok"] += 1
        else:
            contagem["erros"] += 1
            problemas.append({"modelo": nome, "status": status, "mensagem": (r.get("message") or "")[:300]})
    contagem["problemas"] = problemas
    contagem["sucesso"] = proc.returncode == 0
    return contagem


def _gravar_registro(registro: dict) -> None:
    config.RUN_LOG.parent.mkdir(parents=True, exist_ok=True)
    historico = []
    if config.RUN_LOG.exists():
        historico = json.loads(config.RUN_LOG.read_text(encoding="utf-8"))
    historico.append(registro)
    historico = historico[-HISTORICO_MAXIMO:]
    tmp = config.RUN_LOG.with_suffix(".tmp")
    tmp.write_text(json.dumps(historico, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, config.RUN_LOG)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pipeline")
    ap.add_argument("--forcar", action="store_true", help="baixa a bronze inteira de novo")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    reg: dict = {
        "run_id": uuid.uuid4().hex[:12],
        "inicio": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gatilho": os.environ.get("GITHUB_EVENT_NAME", "local"),
        "etapas_s": {},
    }
    try:
        t = time.perf_counter()
        reg["linhas_bronze"] = ingerir(forcar=args.forcar)
        reg["etapas_s"]["ingestao"] = round(time.perf_counter() - t, 1)

        t = time.perf_counter()
        dbt = _rodar_dbt()
        reg["etapas_s"]["dbt"] = round(time.perf_counter() - t, 1)
        reg.update({k: v for k, v in dbt.items() if k != "sucesso"})
        if not dbt["sucesso"]:
            raise RuntimeError(f"dbt build reprovou: {dbt['problemas']}")

        t = time.perf_counter()
        reg.update(publicar())
        reg["etapas_s"]["publicacao"] = round(time.perf_counter() - t, 1)
        reg["status"] = "alerta" if dbt["testes_alerta"] else "sucesso"
        codigo = 0
    except Exception as exc:  # noqa: BLE001 — a execução registra e devolve código 1
        reg["status"] = "falha"
        reg["erro"] = f"{type(exc).__name__}: {exc}".replace(str(config.RAIZ), ".").replace(config.RAIZ.as_posix(), ".")[:500]
        traceback.print_exc()
        codigo = 1

    reg["duracao_s"] = round(time.perf_counter() - t0, 1)
    _gravar_registro(reg)
    print(json.dumps(reg, ensure_ascii=False, indent=1))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
