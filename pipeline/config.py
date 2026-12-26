from __future__ import annotations

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS = Path(os.environ.get("RC_DADOS", RAIZ / "data"))
BRONZE = DADOS / "bronze" / "notas.parquet"
WAREHOUSE = DADOS / "warehouse.duckdb"
SAIDA = RAIZ / "saida"
RUN_LOG = RAIZ / "observabilidade" / "run_log.json"

URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
# Conferido em 25/12/2026. A base é histórica e não muda: se o hash mudar, a carga para.
SHA256 = "572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb"
PLANILHA = "online_retail_II.xlsx"
ABAS = ("Year 2009-2010", "Year 2010-2011")

# O modelo só enxerga até o corte; os 6 meses seguintes são a prova.
CORTE = "2011-06-10"
FIM = "2011-12-10"
