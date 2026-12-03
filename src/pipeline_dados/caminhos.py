"""Normalização e filtro de caminhos de arquivos do repositório."""
import math

from config import PREFIXO_PACOTE, PREFIXOS_EXCLUIDOS


def normalizar_caminho(caminho):
    """Usa '/' como separador e remove o prefixo 'src/'.

    'src\\requests\\utils.py' -> 'requests/utils.py'
    'requests/utils.py'       -> 'requests/utils.py'
    Retorna None para valores ausentes.
    """
    if caminho is None or (isinstance(caminho, float) and math.isnan(caminho)):
        return None
    c = str(caminho).replace("\\", "/")
    if c.startswith("src/"):
        c = c[len("src/"):]
    return c


def arquivo_relevante(caminho):
    """True se o arquivo é código Python do pacote (fora de código vendored)."""
    c = normalizar_caminho(caminho)
    if not c:
        return False
    return (
        c.startswith(PREFIXO_PACOTE)
        and c.endswith(".py")
        and not c.startswith(PREFIXOS_EXCLUIDOS)
    )
