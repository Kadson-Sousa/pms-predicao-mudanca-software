"""Etapa 1 - Extração: lê o histórico Git e gera uma linha por (commit, arquivo).

Saídas (em data/raw/):
  - eventos_brutos_requests.csv : eventos de alteração dos arquivos do pacote
  - metadados_extracao.json     : HEAD, datas do primeiro/último commit etc.
"""
import json
import subprocess
from datetime import datetime, timezone

import pandas as pd

from caminhos import arquivo_relevante, normalizar_caminho
from config import (
    CAMINHO_EVENTOS_BRUTOS,
    CAMINHO_METADADOS,
    CAMINHO_REPOSITORIO,
    URL_REPOSITORIO,
)

COLUNAS_EVENTOS = [
    "commit_hash", "data", "arquivo", "arquivo_antigo", "autor",
    "tipo_modificacao", "linhas_adicionadas", "linhas_removidas",
    "complexidade", "nloc", "token_count", "rename_puro",
]


def garantir_repositorio(commit=None):
    """Garante o clone e, se informado, fixa o checkout em um commit específico."""
    pasta = CAMINHO_REPOSITORIO
    if (pasta / ".git").exists():
        print("Repositório disponível!")
    else:
        if pasta.exists() and any(pasta.iterdir()):
            raise RuntimeError(
                f"{pasta} existe, não está vazia e não é um repositório Git. "
                "Apague a pasta e rode novamente."
            )
        pasta.parent.mkdir(parents=True, exist_ok=True)
        if pasta.exists():  # pasta vazia (ex.: sobra de um zip) atrapalha o clone
            pasta.rmdir()
        print(f"Clonando {URL_REPOSITORIO} ...")
        subprocess.run(["git", "clone", URL_REPOSITORIO, str(pasta)], check=True)

    if commit:
        print(f"Fixando repositório no commit: {commit}")
        subprocess.run(["git", "-C", str(pasta), "checkout", "--detach", commit], check=True)
    return


def _valor_metrica(modificacao, nome):
    try:
        return getattr(modificacao, nome)
    except Exception:  # lizard pode falhar em arquivos com sintaxe estranha
        return None


def eventos_do_commit(commit):
    """Converte um commit do PyDriller em eventos (um por arquivo relevante).

    Regras de recorte:
      - só arquivos .py do pacote `requests/` (layout antigo ou `src/requests/`),
        excluindo código de terceiros embutido (`requests/packages/`);
      - arquivo removido (ou movido para fora do pacote) vira evento DELETE;
      - RENAME é mantido com `arquivo_antigo`, para a limpeza reconstruir a
        identidade do arquivo ao longo do tempo;
      - `rename_puro` marca renomeações sem nenhuma linha alterada.
    """
    eventos = []
    data = commit.committer_date.astimezone(timezone.utc).isoformat()

    for m in commit.modified_files:
        antigo = normalizar_caminho(m.old_path)
        novo = normalizar_caminho(m.new_path)
        rel_antigo = arquivo_relevante(antigo)
        rel_novo = arquivo_relevante(novo)
        if not rel_antigo and not rel_novo:
            continue

        adicionadas = m.added_lines
        removidas = m.deleted_lines
        tipo = m.change_type.name

        if not rel_novo:  # removido ou movido para fora do pacote
            tipo = "DELETE"
            arquivo = antigo
            arquivo_antigo = None
            complexidade = nloc = tokens = None
        else:
            arquivo = novo
            arquivo_antigo = antigo if (rel_antigo and antigo != novo) else None
            complexidade = _valor_metrica(m, "complexity")
            nloc = _valor_metrica(m, "nloc")
            tokens = _valor_metrica(m, "token_count")

        eventos.append({
            "commit_hash": commit.hash,
            "data": data,
            "arquivo": arquivo,
            "arquivo_antigo": arquivo_antigo,
            "autor": commit.author.name,
            "tipo_modificacao": tipo,
            "linhas_adicionadas": adicionadas,
            "linhas_removidas": removidas,
            "complexidade": complexidade,
            "nloc": nloc,
            "token_count": tokens,
            "rename_puro": tipo == "RENAME" and adicionadas == 0 and removidas == 0,
        })
    return eventos


def extrair_eventos():
    """Percorre o histórico (a partir do HEAD) e devolve o DataFrame de eventos."""
    from pydriller import Repository  # import tardio: facilita testes sem PyDriller

    eventos = []
    n_commits = 0
    repo = Repository(
        str(CAMINHO_REPOSITORIO),
        only_modifications_with_file_types=[".py"],
    )
    for commit in repo.traverse_commits():
        n_commits += 1
        eventos.extend(eventos_do_commit(commit))
        if n_commits % 500 == 0:
            print(f"  ... {n_commits} commits com .py processados")

    print(f"Commits com arquivos .py: {n_commits}")
    print(f"Eventos no recorte (pacote requests): {len(eventos)}")
    df = pd.DataFrame(eventos, columns=COLUNAS_EVENTOS)
    return df, n_commits


def _git(*args):
    return subprocess.run(
        ["git", "-C", str(CAMINHO_REPOSITORIO), *args],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def coletar_metadados(n_commits_py, n_eventos):
    """Guarda informações do repositório usadas depois (ex.: data final do histórico)."""
    raizes = _git("log", "--max-parents=0", "--format=%cI").splitlines()
    return {
        "repositorio": URL_REPOSITORIO,
        "head": _git("rev-parse", "HEAD"),
        "total_commits_repositorio": int(_git("rev-list", "--count", "HEAD")),
        "primeiro_commit": min(raizes) if raizes else None,
        "ultimo_commit": _git("log", "-1", "--format=%cI"),
        "commits_com_py": n_commits_py,
        "eventos_extraidos": n_eventos,
        "extraido_em": datetime.now(timezone.utc).isoformat(),
    }


def salvar_dados(df, metadados):
    CAMINHO_EVENTOS_BRUTOS.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(CAMINHO_EVENTOS_BRUTOS, index=False, encoding="utf-8")
    CAMINHO_METADADOS.write_text(
        json.dumps(metadados, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Dados brutos salvos em: {CAMINHO_EVENTOS_BRUTOS}")
    print(f"Metadados salvos em:    {CAMINHO_METADADOS}")


def executar_extracao(commit=None):
    garantir_repositorio(commit=commit)
    df, n_commits = extrair_eventos()
    metadados = coletar_metadados(n_commits, len(df))
    salvar_dados(df, metadados)
    return df


if __name__ == "__main__":
    df = executar_extracao()
    print(df.head())
    print(f"\nTotal de eventos extraídos: {len(df)}")
