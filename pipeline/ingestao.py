"""UCI → bronze: baixa, confere o hash, extrai a planilha e grava em Parquet como texto."""
from __future__ import annotations

import hashlib
import os
import zipfile

import duckdb
import requests

from . import config


class FonteMudou(RuntimeError):
    pass


def conferir(conteudo: bytes) -> None:
    achado = hashlib.sha256(conteudo).hexdigest()
    if achado != config.SHA256:
        raise FonteMudou(f"sha256 {achado}, esperado {config.SHA256}")


def ingerir(forcar: bool = False) -> int:
    if forcar or not config.BRONZE.exists():
        config.BRONZE.parent.mkdir(parents=True, exist_ok=True)
        zipado = config.DADOS / "uci.zip"
        if forcar or not zipado.exists():
            r = requests.get(config.URL, timeout=(10, 180))
            r.raise_for_status()
            zipado.write_bytes(r.content)
        conferir(zipado.read_bytes())
        with zipfile.ZipFile(zipado) as z:
            z.extract(config.PLANILHA, config.DADOS)
        planilha = (config.DADOS / config.PLANILHA).as_posix()
        tmp = config.BRONZE.with_suffix(".tmp")
        abas = " UNION ALL ".join(
            f"SELECT *, '{aba}' AS aba FROM read_xlsx('{planilha}', sheet = '{aba}', all_varchar = true)"  # noqa: S608 abas e caminho são constantes
            for aba in config.ABAS)
        con = duckdb.connect()
        con.execute("INSTALL excel; LOAD excel; SET preserve_insertion_order = true")
        con.execute(f"COPY (SELECT row_number() OVER () AS linha, * FROM ({abas})) TO '{tmp.as_posix()}' (FORMAT parquet)")  # noqa: S608
        con.close()
        os.replace(tmp, config.BRONZE)
    return duckdb.execute("SELECT count(*) FROM read_parquet(?)", [str(config.BRONZE)]).fetchone()[0]
