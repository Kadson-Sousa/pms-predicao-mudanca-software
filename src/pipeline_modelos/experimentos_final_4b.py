"""Módulo 2 - Etapa 4B: treino final do campeão, escolha do limiar e exportação do binário.

Entrada : saida_4a/champion.yaml (configuração escolhida na validação pela 4A)
Saída   : saida_4b/pms_modelo.joblib            (pipeline + features + limiar + metadados)
          saida_4b/metricas_teste_final.json    (métricas no teste, com e sem o limiar escolhido)

Regras:
  - A divisão é a MESMA da etapa 4A (70/15/15 por data, com purga de 90 dias).
  - O modelo é treinado só com o bloco de treino (1.953 linhas), como na 4A.
  - O limiar é escolhido na VALIDAÇÃO (432 linhas), maximizando o F1.
    Em caso de empate, fica o valor mais próximo de 0,5.
  - O teste é avaliado depois da escolha, uma única vez. Ele já tinha sido
    usado no relatório da 4A, o que é registrado como limitação no model card.
"""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

RAIZ = Path(__file__).resolve().parents[2]
CAMINHO_BASE = RAIZ / "data" / "processed" / "base_pms_requests.csv"
CAMINHO_YAML = RAIZ / "saida_4a" / "champion.yaml"
PASTA_SAIDA = RAIZ / "saida_4b"
VERSAO = "1.1.0"
SEED = 42
TOLERANCIA = 0.001

COL_ALVO = "alterou_proximo_periodo"
COL_TEMPO = "data_referencia"
PURGA_DIAS = 90
FRACAO_TREINO, FRACAO_VAL = 0.70, 0.15
LIMIARES = np.round(np.arange(20, 81) / 100, 2)  # 0,20 a 0,80, passo 0,01


def split_temporal(df):
    """Mesma lógica do experimentos_4a.split_temporal: treino, validação e teste."""
    datas = np.sort(df[COL_TEMPO].unique())
    corte_val = datas[int(FRACAO_TREINO * len(datas))]
    corte_teste = datas[int((FRACAO_TREINO + FRACAO_VAL) * len(datas))]
    purga = pd.Timedelta(days=PURGA_DIAS)
    t = df[COL_TEMPO]
    treino = df[t < corte_val - purga]
    validacao = df[(t >= corte_val) & (t < corte_teste - purga)]
    teste = df[t >= corte_teste]
    return treino, validacao, teste


def construir_preprocessador(colunas):
    """Mesma definição do 4A: imputação por mediana, log1p e padronização."""
    numerico = Pipeline(
        steps=[
            ("imp", SimpleImputer(strategy="median")),
            ("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
            ("sc", StandardScaler()),
        ]
    )
    return ColumnTransformer(transformers=[("num", numerico, colunas)])


def construir_modelo(config):
    if config["algoritmo"] != "regressao_logistica":
        raise ValueError(f"Algoritmo não suportado neste script: {config['algoritmo']}")
    return LogisticRegression(
        C=float(config["hiperparametros"]["C"]),
        class_weight="balanced",
        max_iter=1000,
    )


def f1_por_limiar(y, proba):
    return np.array([f1_score(y, (proba >= l).astype(int), zero_division=0) for l in LIMIARES])


def escolher_limiar(y_val, proba_val):
    """Maior F1 na validação. Empate: o limiar mais próximo de 0,5."""
    f1s = f1_por_limiar(y_val, proba_val)
    melhor = f1s.max()
    candidatos = LIMIARES[np.isclose(f1s, melhor)]
    escolhido = candidatos[np.argmin(np.abs(candidatos - 0.5))]
    return float(escolhido), float(melhor), f1s


def calcular_metricas(y, proba, limiar):
    pred = (proba >= limiar).astype(int)
    return {
        "f1": f1_score(y, pred, zero_division=0),
        "precision": precision_score(y, pred, zero_division=0),
        "recall": recall_score(y, pred, zero_division=0),
        "roc_auc": roc_auc_score(y, proba),
        "pr_auc": average_precision_score(y, proba),
    }


def main():
    with open(CAMINHO_YAML, encoding="utf-8") as f:
        config = yaml.safe_load(f)

    colunas = config["colunas_entrada"]
    referencia = config["metricas_teste"]

    df = pd.read_csv(CAMINHO_BASE, parse_dates=[COL_TEMPO])
    treino, validacao, teste = split_temporal(df)
    print(f"Treino: {len(treino)} | Validação: {len(validacao)} | Teste: {len(teste)}")

    pipeline = Pipeline(
        steps=[
            ("prep", construir_preprocessador(colunas)),
            ("clf", construir_modelo(config)),
        ]
    )
    pipeline.fit(treino[colunas], treino[COL_ALVO])

    # 1. Limiar escolhido na validação (o teste ainda não entrou)
    proba_val = pipeline.predict_proba(validacao[colunas])[:, 1]
    limiar, f1_val, f1s = escolher_limiar(validacao[COL_ALVO], proba_val)
    print(f"\nLimiar escolhido na validação: {limiar:.2f} (F1 = {f1_val:.4f})")
    print(f"F1 na validação com 0,50: {f1s[np.argmin(np.abs(LIMIARES - 0.5))]:.4f}")

    # 2. Teste, avaliado uma única vez, com 0,5 (para conferir com a 4A) e com o limiar escolhido
    proba_teste = pipeline.predict_proba(teste[colunas])[:, 1]
    metricas_05 = calcular_metricas(teste[COL_ALVO], proba_teste, 0.5)
    metricas_lim = calcular_metricas(teste[COL_ALVO], proba_teste, limiar)

    print("\nConferência com o relatório do 4A (limiar 0,5):")
    divergencias = []
    for nome in ["f1", "precision", "recall", "roc_auc", "pr_auc"]:
        diff = abs(metricas_05[nome] - referencia[nome])
        if diff > TOLERANCIA:
            divergencias.append(nome)
        print(f"  {nome:10s} final={metricas_05[nome]:.4f}  4A={referencia[nome]:.4f}  dif={diff:.4f}")
    if divergencias:
        print(f"Atenção: {divergencias} diferem do relatório da 4A.")
    else:
        print("As métricas com 0,5 batem com o relatório da 4A.")

    print(f"\nTeste com o limiar escolhido ({limiar:.2f}):")
    for nome in ["f1", "precision", "recall", "roc_auc", "pr_auc"]:
        print(f"  {nome:10s} {metricas_lim[nome]:.4f}")

    # 3. Exportação
    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
    pacote = {
        "pipeline": pipeline,
        "features": colunas,
        "limiar": limiar,
        "versao": VERSAO,
        "algoritmo": config["algoritmo"],
        "hiperparametros": config["hiperparametros"],
        "desbalanceamento": config["desbalanceamento"],
        "criterio_limiar": "maior F1 na validação (empate: mais próximo de 0,5)",
    }
    joblib.dump(pacote, PASTA_SAIDA / "pms_modelo.joblib")

    resumo = {
        "limiar_escolhido": limiar,
        "criterio_limiar": "maior F1 na validação (empate: mais próximo de 0,5)",
        "f1_validacao_no_limiar_escolhido": round(f1_val, 4),
        "teste_com_limiar_0_5": {k: round(v, 4) for k, v in metricas_05.items()},
        "teste_com_limiar_escolhido": {k: round(v, 4) for k, v in metricas_lim.items()},
    }
    (PASTA_SAIDA / "metricas_teste_final.json").write_text(
        json.dumps(resumo, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\nBinário salvo em: {PASTA_SAIDA / 'pms_modelo.joblib'}")


if __name__ == "__main__":
    main()
