"""Testes do pipeline de dados (não precisam de rede nem de PyDriller).

Rodar da raiz do projeto:  python -m pytest tests/ -v   (ou: python tests/test_pipeline.py)
"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "pipeline_dados"))

from caminhos import arquivo_relevante, normalizar_caminho  # noqa: E402
from extracao import eventos_do_commit  # noqa: E402
from limpeza import (  # noqa: E402
    FEATURES, NOME_ROTULO, construir_base, dividir_temporal,
    limpar_eventos, resolver_renomeacoes, validar_base,
)

BASE0 = datetime(2020, 1, 1, tzinfo=timezone.utc)


def _evento(dia, arquivo, tipo="MODIFY", add=10, rem=2, autor="ana",
            antigo=None, cx=5.0, nloc=100.0, tok=500.0, rename_puro=False):
    return {
        "commit_hash": f"h{dia}{arquivo}{tipo}",
        "data": (BASE0 + timedelta(days=dia)).isoformat(),
        "arquivo": arquivo, "arquivo_antigo": antigo, "autor": autor,
        "tipo_modificacao": tipo, "linhas_adicionadas": add, "linhas_removidas": rem,
        "complexidade": cx, "nloc": nloc, "token_count": tok, "rename_puro": rename_puro,
    }


def test_normalizacao_e_filtro():
    assert normalizar_caminho("src\\requests\\utils.py") == "requests/utils.py"
    assert normalizar_caminho("requests/utils.py") == "requests/utils.py"
    assert arquivo_relevante("src/requests/api.py")
    assert arquivo_relevante("requests/api.py")
    assert arquivo_relevante("src/requests/packages.py")          # shim atual: mantém
    assert not arquivo_relevante("requests/packages/urllib3/x.py")  # vendored: exclui
    assert not arquivo_relevante("tests/test_utils.py")
    assert not arquivo_relevante("docs/conf.py")
    assert not arquivo_relevante("src/requests/data.json")
    assert not arquivo_relevante(None)


def _mod(old, new, tipo, add=1, rem=0):
    return SimpleNamespace(old_path=old, new_path=new, change_type=SimpleNamespace(name=tipo),
                           added_lines=add, deleted_lines=rem, complexity=3, nloc=10, token_count=50)


def test_eventos_do_commit():
    commit = SimpleNamespace(
        hash="abc", committer_date=datetime(2023, 8, 13, 14, 46, tzinfo=timezone(timedelta(hours=-7))),
        author=SimpleNamespace(name="x"),
        modified_files=[
            _mod("requests/a.py", "src/requests/a.py", "RENAME", 0, 0),   # mudança de layout: renome puro
            _mod("requests/b.py", None, "DELETE", 0, 7),
            _mod("tests/t.py", "tests/t.py", "MODIFY"),                    # fora do recorte
            _mod("requests/packages/u/x.py", "requests/packages/u/x.py", "MODIFY"),  # vendored
            _mod(None, "src/requests/c.py", "ADD", 5, 0),
        ],
    )
    ev = eventos_do_commit(commit)
    assert [e["arquivo"] for e in ev] == ["requests/a.py", "requests/b.py", "requests/c.py"]
    assert ev[0]["rename_puro"] is True and ev[0]["arquivo_antigo"] is None
    assert ev[1]["tipo_modificacao"] == "DELETE" and ev[1]["complexidade"] is None
    assert ev[2]["tipo_modificacao"] == "ADD"
    assert ev[0]["data"].endswith("+00:00") and ev[0]["data"].startswith("2023-08-13T21:46")  # UTC


def test_renomeacao_mantem_identidade():
    df = pd.DataFrame([
        _evento(0, "requests/velho.py", "ADD"),
        _evento(50, "requests/velho.py"),
        _evento(100, "requests/novo.py", "RENAME", add=0, rem=0, antigo="requests/velho.py",
                rename_puro=True),
        _evento(150, "requests/novo.py"),
    ])
    ev = resolver_renomeacoes(limpar_eventos(df))
    assert set(ev["arquivo"]) == {"requests/novo.py"}
    assert int(ev["alteracao_real"].sum()) == 3  # ADD + 2 MODIFY; renome puro não conta


def test_sem_vazamento_e_rotulo():
    # arquivo criado no dia 0; alterado nos dias 100 e 300; histórico até o dia 400
    df = pd.DataFrame([_evento(0, "requests/a.py", "ADD", add=50, rem=0),
                       _evento(100, "requests/a.py", add=7, rem=3),
                       _evento(300, "requests/a.py", add=4, rem=1, cx=9.0)])
    ev = resolver_renomeacoes(limpar_eventos(df))
    fim = pd.Timestamp(BASE0 + timedelta(days=400))
    base, _ = construir_base(ev, fim, obs_dias=60, rotulo_dias=60, passo_dias=30)
    base["dia"] = (base["data_referencia"] - pd.Timestamp("2020-01-01")).dt.days
    por_dia = base.set_index("dia")

    # T = dia 60: [60,120) contém o dia 100 -> positivo
    assert por_dia.loc[60, NOME_ROTULO] == 1
    # T = dia 120: [120,180) não tem alterações -> negativo; janela de obs [60,120) tem o dia 100
    assert por_dia.loc[120, NOME_ROTULO] == 0
    assert por_dia.loc[120, "qtd_alteracoes_obs"] == 1
    assert por_dia.loc[120, "churn_obs"] == 10
    # T = dia 300: o evento do dia 300 é FUTURO (rótulo=1) e NÃO pode aparecer nas features
    assert por_dia.loc[300, NOME_ROTULO] == 1
    assert por_dia.loc[300, "qtd_alteracoes_obs"] == 0
    assert por_dia.loc[300, "complexidade"] == 5.0      # ainda não viu o cx=9.0 do dia 300
    assert por_dia.loc[330, "complexidade"] == 9.0      # a partir daí vê
    # T nunca ultrapassa data_fim - rotulo
    assert base["dia"].max() <= 340
    validar_base(base.drop(columns="dia"))


def test_arquivo_removido_na_janela_do_rotulo_e_descartado():
    df = pd.DataFrame([_evento(0, "requests/a.py", "ADD"), _evento(10, "requests/a.py"),
                       _evento(150, "requests/a.py", "DELETE", add=0, rem=60, cx=None, nloc=None, tok=None),
                       _evento(0, "requests/b.py", "ADD"), _evento(380, "requests/b.py")])
    ev = resolver_renomeacoes(limpar_eventos(df))
    fim = pd.Timestamp(BASE0 + timedelta(days=400))
    base, resumo = construir_base(ev, fim, obs_dias=60, rotulo_dias=60, passo_dias=30)
    base["dia"] = (base["data_referencia"] - pd.Timestamp("2020-01-01")).dt.days
    a = base[base["arquivo"] == "requests/a.py"]
    assert a["dia"].max() < 150              # depois de removido, não há amostras
    assert not a["dia"].between(91, 150).any()   # janelas que contêm a remoção foram descartadas
    assert resumo["descartes"]["removidos_na_janela_do_rotulo"] > 0


def test_split_temporal_sem_sobreposicao():
    df = pd.DataFrame([_evento(0, "requests/a.py", "ADD")] +
                      [_evento(d, "requests/a.py") for d in range(20, 900, 40)] +
                      [_evento(0, "requests/b.py", "ADD"), _evento(500, "requests/b.py")])
    ev = resolver_renomeacoes(limpar_eventos(df))
    base, _ = construir_base(ev, pd.Timestamp(BASE0 + timedelta(days=1000)),
                             obs_dias=90, rotulo_dias=60, passo_dias=30)
    treino, teste = dividir_temporal(base, 0.3, rotulo_dias=60)
    assert len(treino) and len(teste)
    assert treino["data_referencia"].max() + pd.Timedelta(days=60) <= teste["data_referencia"].min()


if __name__ == "__main__":
    for nome, fn in list(globals().items()):
        if nome.startswith("test_"):
            fn()
            print("OK", nome)
