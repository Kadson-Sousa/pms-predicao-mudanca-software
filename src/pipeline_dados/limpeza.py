"""Etapa 2 - Limpeza, tratamento e construção da base PMS.

1. limpar_eventos        : tipos, duplicatas, caminhos, flags
2. resolver_renomeacoes  : mesmo arquivo = mesma identidade ao longo do tempo
3. construir_base        : janelas deslizantes (features do passado + rótulo do futuro)
4. validar_base          : checagens de consistência
5. dividir_temporal      : split treino/teste respeitando o tempo (usado no Módulo 2)
"""
import json
from collections import defaultdict

import numpy as np
import pandas as pd

from caminhos import arquivo_relevante, normalizar_caminho
from config import (
    CAMINHO_BASE,
    CAMINHO_EVENTOS_BRUTOS,
    CAMINHO_EVENTOS_LIMPOS,
    CAMINHO_METADADOS,
    CAMINHO_RESUMO,
    NOME_ROTULO,
    OBS_DIAS,
    PASSO_DIAS,
    ROTULO_DIAS,
)

METRICAS = ["complexidade", "nloc", "token_count"]

FEATURES = [
    "qtd_alteracoes_obs",          # nº de commits que alteraram o arquivo na janela de observação
    "qtd_alteracoes_30d",          # idem, nos últimos 30 dias antes de T
    "linhas_adicionadas_obs",
    "linhas_removidas_obs",
    "churn_obs",                   # adicionadas + removidas
    "qtd_autores_obs",
    "dias_desde_ultima_alteracao",
    "idade_dias",                  # tempo desde que o arquivo passou a existir
    "qtd_alteracoes_total_ate_T",  # histórico completo antes de T
    "complexidade",                # último valor conhecido antes de T
    "nloc",
    "token_count",
]


# --------------------------------------------------------------- 1. limpeza
def carregar_eventos(caminho=CAMINHO_EVENTOS_BRUTOS):
    return pd.read_csv(caminho)


def limpar_eventos(df):
    """Padroniza tipos e caminhos. NÃO preenche métricas ausentes com 0."""
    df = df.drop_duplicates().copy()

    if "arquivo_antigo" not in df.columns:
        df["arquivo_antigo"] = None
    df["arquivo"] = df["arquivo"].map(normalizar_caminho)
    df["arquivo_antigo"] = df["arquivo_antigo"].map(normalizar_caminho)

    df["data"] = pd.to_datetime(df["data"], errors="coerce", utc=True)
    df = df.dropna(subset=["data", "arquivo"])
    df = df[df["arquivo"].map(arquivo_relevante)].copy()

    for coluna in ["linhas_adicionadas", "linhas_removidas"]:
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0)
    # Complexidade/nloc/tokens ausentes continuam NaN (ausente != zero):
    # depois usamos o último valor conhecido do arquivo.
    for coluna in METRICAS:
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce")

    if "rename_puro" in df.columns:
        df["rename_puro"] = df["rename_puro"].astype(bool)
    else:
        df["rename_puro"] = (
            (df["tipo_modificacao"] == "RENAME")
            & (df["linhas_adicionadas"] == 0)
            & (df["linhas_removidas"] == 0)
        )

    # Alteração "real" = mudou o conteúdo do código (exclui remoção e renomeação pura)
    df["alteracao_real"] = (df["tipo_modificacao"] != "DELETE") & ~df["rename_puro"]

    # Data de trabalho: UTC sem fuso, precisão de nanossegundos (para numpy)
    df["dt"] = df["data"].dt.tz_localize(None).astype("datetime64[ns]")

    return df.sort_values(["dt", "commit_hash", "arquivo"]).reset_index(drop=True)


def resolver_renomeacoes(df):
    """Faz um arquivo renomeado manter a mesma identidade (o nome mais recente).

    Se `a.py` foi renomeado para `b.py` em D, eventos de `a.py` anteriores a D
    passam a ser de `b.py` (e assim sucessivamente, se houver nova renomeação).
    """
    df = df.copy()
    renomeacoes = df[
        (df["tipo_modificacao"] == "RENAME")
        & df["arquivo_antigo"].notna()
        & (df["arquivo_antigo"] != df["arquivo"])
    ]
    por_antigo = defaultdict(list)
    for data, antigo, novo in zip(
        renomeacoes["dt"], renomeacoes["arquivo_antigo"], renomeacoes["arquivo"]
    ):
        por_antigo[antigo].append((data, novo))

    def resolver(arquivo, data):
        atual, instante = arquivo, data
        while True:
            candidatas = [(d, n) for d, n in por_antigo.get(atual, []) if d > instante]
            if not candidatas:
                return atual
            instante, atual = min(candidatas)

    df["arquivo"] = [resolver(a, d) for a, d in zip(df["arquivo"], df["dt"])]
    return df.sort_values(["dt", "commit_hash", "arquivo"]).reset_index(drop=True)


# -------------------------------------------------------- 3. base com janelas
def _intervalos_de_vida(datas, tipos):
    """Períodos em que o arquivo existe: [(inicio, fim|None), ...]."""
    intervalos, inicio = [], None
    for data, tipo in zip(datas, tipos):
        if tipo == "DELETE":
            if inicio is not None:
                intervalos.append((inicio, data))
                inicio = None
        elif inicio is None:
            inicio = data
    if inicio is not None:
        intervalos.append((inicio, None))
    return intervalos


def _ns(timestamp):
    ts = pd.Timestamp(timestamp)
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC").tz_localize(None)
    return np.datetime64(ts.to_datetime64(), "ns")


def construir_base(eventos, data_fim, obs_dias=OBS_DIAS, rotulo_dias=ROTULO_DIAS,
                   passo_dias=PASSO_DIAS):
    """Cria uma linha por (arquivo, data de referência T).

    Features: só eventos com data em [T - obs, T)  -> nada do futuro.
    Rótulo:   1 se há alteração real em [T, T + rotulo).
    T só vai até (data_fim - rotulo), para o rótulo nunca ficar "cortado".
    Só entram arquivos que existem em T.
    """
    ev = eventos.sort_values(["dt", "commit_hash"]).reset_index(drop=True)
    dias = lambda n: np.timedelta64(int(n), "D")

    primeiro = ev["dt"].min()
    fim = _ns(data_fim)
    inicio_grade = primeiro + pd.Timedelta(days=obs_dias)
    fim_grade = pd.Timestamp(fim) - pd.Timedelta(days=rotulo_dias)
    if fim_grade < inicio_grade:
        raise ValueError(
            "Histórico curto demais para as janelas escolhidas "
            f"(obs={obs_dias}d, rótulo={rotulo_dias}d)."
        )
    grade = pd.date_range(inicio_grade, fim_grade, freq=f"{int(passo_dias)}D")
    T_all = grade.to_numpy().astype("datetime64[ns]")

    partes = []
    descartes = {"removidos_na_janela_do_rotulo": 0, "sem_metricas": 0}
    auditoria_arquivos = []

    for arquivo, g in ev.groupby("arquivo", sort=True):
        t_todos = g["dt"].to_numpy().astype("datetime64[ns]")
        tipos = g["tipo_modificacao"].to_numpy()

        # --- em quais datas T o arquivo existe (e desde quando)
        vivo = np.zeros(len(T_all), dtype=bool)
        nascimento = np.full(len(T_all), np.datetime64("NaT"), dtype="datetime64[ns]")
        for ini, fim_vida in _intervalos_de_vida(t_todos, tipos):
            m = T_all > ini
            if fim_vida is not None:
                m &= T_all <= fim_vida
            vivo |= m
            nascimento[m] = ini
        if not vivo.any():
            auditoria_arquivos.append({
                "arquivo": arquivo,
                "datas_referencia_enquanto_existia": 0,
                "amostras_descartadas_por_remocao": 0,
                "amostras_descartadas_por_metricas_ausentes": 0,
                "amostras_validas": 0,
                "motivo_sem_amostra": "nao_existia_em_data_de_referencia",
            })
            continue
        idx = np.flatnonzero(vivo)
        T = T_all[idx]
        nasc = nascimento[idx]

        # --- eventos que contam como alteração
        alt = g[g["alteracao_real"]]
        t_alt = alt["dt"].to_numpy().astype("datetime64[ns]")
        cs_add = np.concatenate([[0], np.cumsum(alt["linhas_adicionadas"].to_numpy())])
        cs_rem = np.concatenate([[0], np.cumsum(alt["linhas_removidas"].to_numpy())])
        autores = alt["autor"].to_numpy()

        i_T = np.searchsorted(t_alt, T, side="left")                      # eventos < T
        i_obs = np.searchsorted(t_alt, T - dias(obs_dias), side="left")   # >= T - obs
        i_30 = np.searchsorted(t_alt, T - dias(30), side="left")
        i_rot = np.searchsorted(t_alt, T + dias(rotulo_dias), side="left")  # < T + rótulo

        add_obs = cs_add[i_T] - cs_add[i_obs]
        rem_obs = cs_rem[i_T] - cs_rem[i_obs]
        n_autores = np.array([len(set(autores[a:b])) for a, b in zip(i_obs, i_T)])

        idade = ((T - nasc) / dias(1)).astype(int)
        if len(t_alt):
            ultima = np.where(i_T > 0, t_alt[np.maximum(i_T - 1, 0)], np.datetime64("NaT"))
            desde_ultima = np.where(
                i_T > 0, ((T - ultima) / dias(1)), idade
            ).astype(int)
        else:
            desde_ultima = idade

        rotulo = (i_rot > i_T).astype(int)

        # --- arquivo removido dentro da janela do rótulo: situação ambígua, descarta
        t_del = t_todos[tipos == "DELETE"]
        deletado = np.searchsorted(t_del, T + dias(rotulo_dias), side="left") > \
            np.searchsorted(t_del, T, side="left")

        # --- métricas: último valor conhecido antes de T (ffill, sem olhar o futuro)
        gm = g[g["tipo_modificacao"] != "DELETE"]
        t_m = gm["dt"].to_numpy().astype("datetime64[ns]")
        valores = gm[METRICAS].ffill().to_numpy(dtype=float)
        pos = np.searchsorted(t_m, T, side="left") - 1
        metricas = np.where(
            (pos >= 0)[:, None], valores[np.maximum(pos, 0)], np.nan
        ) if len(t_m) else np.full((len(T), len(METRICAS)), np.nan)

        parte = pd.DataFrame({
            "arquivo": arquivo,
            "data_referencia": pd.to_datetime(T),
            "qtd_alteracoes_obs": i_T - i_obs,
            "qtd_alteracoes_30d": i_T - i_30,
            "linhas_adicionadas_obs": add_obs,
            "linhas_removidas_obs": rem_obs,
            "churn_obs": add_obs + rem_obs,
            "qtd_autores_obs": n_autores,
            "dias_desde_ultima_alteracao": desde_ultima,
            "idade_dias": idade,
            "qtd_alteracoes_total_ate_T": i_T,
            "complexidade": metricas[:, 0],
            "nloc": metricas[:, 1],
            "token_count": metricas[:, 2],
            NOME_ROTULO: rotulo,
        })

        n_remocao = int(deletado.sum())
        descartes["removidos_na_janela_do_rotulo"] += n_remocao
        parte = parte[~deletado]
        sem_met = parte[METRICAS].isna().any(axis=1)
        n_sem_metricas = int(sem_met.sum())
        descartes["sem_metricas"] += n_sem_metricas
        parte_valida = parte[~sem_met]
        n_validas = len(parte_valida)
        if n_validas:
            motivo = None
        elif n_remocao and not len(parte):
            motivo = "todas_as_amostras_descartadas_por_remocao"
        elif n_sem_metricas:
            motivo = "sem_metricas_validas"
        else:
            motivo = "sem_amostra_valida"
        auditoria_arquivos.append({
            "arquivo": arquivo,
            "datas_referencia_enquanto_existia": int(len(T)),
            "amostras_descartadas_por_remocao": n_remocao,
            "amostras_descartadas_por_metricas_ausentes": n_sem_metricas,
            "amostras_validas": int(n_validas),
            "motivo_sem_amostra": motivo,
        })
        if n_validas:
            partes.append(parte_valida)

    if not partes:
        raise ValueError("Nenhuma amostra gerada: verifique os dados de entrada.")

    base = pd.concat(partes, ignore_index=True)
    base = base.sort_values(["data_referencia", "arquivo"]).reset_index(drop=True)

    resumo = {
        "parametros": {"obs_dias": obs_dias, "rotulo_dias": rotulo_dias, "passo_dias": passo_dias},
        "data_inicio_historico": str(primeiro),
        "data_fim_historico": str(pd.Timestamp(fim)),
        "primeira_data_referencia": str(base["data_referencia"].min().date()),
        "ultima_data_referencia": str(base["data_referencia"].max().date()),
        "datas_de_referencia": int(len(grade)),
        "amostras": int(len(base)),
        "arquivos": int(base["arquivo"].nunique()),
        "positivos": int(base[NOME_ROTULO].sum()),
        "taxa_positivos": round(float(base[NOME_ROTULO].mean()), 4),
        "descartes": descartes,
        "auditoria_arquivos": {
            "arquivos_com_eventos": int(len(auditoria_arquivos)),
            "arquivos_com_amostras_validas": int(sum(a["amostras_validas"] > 0 for a in auditoria_arquivos)),
            "arquivos_sem_amostras_validas": [
                a for a in auditoria_arquivos if a["amostras_validas"] == 0
            ],
            "detalhes_por_arquivo": auditoria_arquivos,
        },
    }
    return base, resumo


# ------------------------------------------------------------- 4. validação
def validar_base(base):
    erros = []
    if not set(base[NOME_ROTULO].unique()) <= {0, 1}:
        erros.append("rótulo não binário")
    if base[FEATURES].isna().any().any():
        erros.append("há NaN nas features")
    if (base[FEATURES] < 0).any().any():
        erros.append("há features negativas")
    if base.duplicated(["arquivo", "data_referencia"]).any():
        erros.append("(arquivo, data_referencia) duplicado")
    if base[NOME_ROTULO].nunique() < 2:
        erros.append("rótulo com uma única classe")
    if erros:
        raise ValueError("Base inválida: " + "; ".join(erros))
    print("Validação da base: OK")


# --------------------------------------------------- 5. split temporal (M2)
def dividir_temporal(base, fracao_teste=0.2, rotulo_dias=ROTULO_DIAS):
    """Separa treino/teste pelo tempo, com 'purga' para não haver sobreposição.

    Teste  : T >= corte
    Treino : T <= corte - rotulo_dias  (a janela de rótulo do treino termina
             antes do início do teste)
    """
    datas = np.sort(base["data_referencia"].unique())
    corte = pd.Timestamp(datas[int(len(datas) * (1 - fracao_teste))])
    treino = base[base["data_referencia"] <= corte - pd.Timedelta(days=rotulo_dias)]
    teste = base[base["data_referencia"] >= corte]
    return treino, teste


# ------------------------------------------------------------- orquestração
def salvar_base(base, eventos, resumo):
    CAMINHO_BASE.parent.mkdir(parents=True, exist_ok=True)
    saida = base.copy()
    saida["data_referencia"] = saida["data_referencia"].dt.strftime("%Y-%m-%d")
    saida.to_csv(CAMINHO_BASE, index=False, encoding="utf-8")

    cols = [c for c in eventos.columns if c not in ("dt",)]
    eventos[cols].to_csv(CAMINHO_EVENTOS_LIMPOS, index=False, encoding="utf-8")
    CAMINHO_RESUMO.write_text(json.dumps(resumo, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Base PMS salva em:      {CAMINHO_BASE}")
    print(f"Eventos limpos em:      {CAMINHO_EVENTOS_LIMPOS}")
    print(f"Resumo salvo em:        {CAMINHO_RESUMO}")


def _data_fim(eventos):
    if CAMINHO_METADADOS.exists():
        meta = json.loads(CAMINHO_METADADOS.read_text(encoding="utf-8"))
        if meta.get("ultimo_commit"):
            return pd.Timestamp(meta["ultimo_commit"])
    print("AVISO: metadados ausentes; usando a data do último evento como fim do histórico.")
    return eventos["dt"].max()


def executar_limpeza(obs_dias=OBS_DIAS, rotulo_dias=ROTULO_DIAS, passo_dias=PASSO_DIAS):
    bruto = carregar_eventos()
    eventos = resolver_renomeacoes(limpar_eventos(bruto))
    print(f"Eventos: {len(bruto)} brutos -> {len(eventos)} após limpeza")
    print(f"Arquivos distintos (após resolver renomeações): {eventos['arquivo'].nunique()}")

    base, resumo = construir_base(
        eventos, _data_fim(eventos), obs_dias, rotulo_dias, passo_dias
    )
    validar_base(base)
    salvar_base(base, eventos, resumo)
    return base, resumo


if __name__ == "__main__":
    base, resumo = executar_limpeza()
    print(base.head())
    print(json.dumps(resumo, indent=2, ensure_ascii=False))
