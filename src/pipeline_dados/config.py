"""Configuração central do pipeline de dados (PMS - Predição de Mudança de Software).

Todos os parâmetros que afetam o recorte dos dados ficam aqui, para que o
racional seja fácil de explicar (e de alterar) na arguição.
"""
from pathlib import Path

# Raiz do projeto (…/PMS), independente de onde o script é executado
RAIZ = Path(__file__).resolve().parents[2]

# ---------------------------------------------------------------- repositório
URL_REPOSITORIO = "https://github.com/psf/requests.git"
CAMINHO_REPOSITORIO = RAIZ / "data" / "raw" / "requests"

# ------------------------------------------------------------------- arquivos
CAMINHO_EVENTOS_BRUTOS = RAIZ / "data" / "raw" / "eventos_brutos_requests.csv"
CAMINHO_METADADOS = RAIZ / "data" / "raw" / "metadados_extracao.json"
CAMINHO_EVENTOS_LIMPOS = RAIZ / "data" / "processed" / "eventos_limpos_requests.csv"
CAMINHO_BASE = RAIZ / "data" / "processed" / "base_pms_requests.csv"
CAMINHO_RESUMO = RAIZ / "data" / "processed" / "resumo_base.json"
PASTA_RELATORIOS = RAIZ / "reports"

# --------------------------------------------------- recorte (o que é "código")
# Caminhos são normalizados (barras "/" e sem o prefixo "src/") antes do filtro,
# então o mesmo arquivo é reconhecido no layout antigo (requests/x.py) e no
# layout atual (src/requests/x.py).
PREFIXO_PACOTE = "requests/"
# Código de terceiros embutido no repositório (não é código "do projeto")
PREFIXOS_EXCLUIDOS = ("requests/packages/",)

# ----------------------------------------------------------- janelas de tempo
# Para cada arquivo e cada data de referência T:
#   features  -> calculadas só com eventos em  [T - OBS_DIAS, T)   (passado)
#   rótulo    -> 1 se houve alteração em       [T, T + ROTULO_DIAS) (futuro)
OBS_DIAS = 180
ROTULO_DIAS = 90
PASSO_DIAS = 30  # distância entre duas datas de referência consecutivas

NOME_ROTULO = "alterou_proximo_periodo"
