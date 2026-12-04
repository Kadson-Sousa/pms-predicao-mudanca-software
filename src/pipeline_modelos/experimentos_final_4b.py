"""Módulo 2 - Etapa 4B: treino final do campeão e exportação do binário.

Entrada : saida_4a/champion.yaml (configuração escolhida na validação pela 4A)
Saída   : models/pms_modelo.joblib            (pipeline completo + metadados)
          models/metricas_teste_final.json    (métricas no teste, recalculadas)

Regras:
  - A divisão treino/validação/teste é a MESMA da etapa 4A (70/15/15 por data,
    com purga de 90 dias). Sem isso, o teste não seria o mesmo.
  - O pré-processador é ajustado somente com o treino.
  - O limiar vem do yaml. Não é escolhido olhando o teste.
  - O teste é avaliado uma única vez e comparado com metricas_teste do yaml.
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
PASTA_MODELOS = RAIZ / "models"
VERSAO = "1.0.0"
SEED = 42
TOLERANCIA = 0.001  # com a mesma divisão, as métricas devem coincidir (arredondamento)

# Mesmos parâmetros do 4A (experimentos_4a.py)
COL_ALVO = "alterou_proximo_periodo"
COL_TEMPO = "data_referencia"
PURGA_DIAS = 90
FRACAO_TREINO, FRACAO_VAL = 0.70, 0.15


def split_temporal(df):
    """Mesma lógica do experimentos_4a.split_temporal."""
    datas = np.sort(df[COL_TEMPO].unique())
    corte_val = datas[int(FRACAO_TREINO * len(datas))]
    corte_teste = datas[int((FRACAO_TREINO + FRACAO_VAL) * len(datas))]
    purga = pd.Timedelta(days=PURGA_DIAS)
    t = df[COL_TEMPO]
    treino = df[t < corte_val - purga]
    teste = df[t >= corte_teste]
    return treino, teste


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
    limiar = float(config["limiar"])

    df = pd.read_csv(CAMINHO_BASE, parse_dates=[COL_TEMPO])
    treino, teste = split_temporal(df)
    print(f"Treino: {len(treino)} linhas | Teste: {len(teste)} linhas")

    pipeline = Pipeline(
        steps=[
            ("prep", construir_preprocessador(colunas)),
            ("clf", construir_modelo(config)),
        ]
    )
    pipeline.fit(treino[colunas], treino[COL_ALVO])

    proba_teste = pipeline.predict_proba(teste[colunas])[:, 1]
    metricas = calcular_metricas(teste[COL_ALVO], proba_teste, limiar)

    referencia = config["metricas_teste"]
    print("\nMétricas no teste (recalculadas) x relatório do 4A:")
    divergencias = []
    for nome, valor in metricas.items():
        chave = "roc_auc" if nome == "roc_auc" else nome
        ref = referencia[chave]
        diff = abs(valor - ref)
        if diff > TOLERANCIA:
            divergencias.append(nome)
        marca = "" if diff <= TOLERANCIA else "  <- diferente"
        print(f"  {nome:10s} final={valor:.4f}  4A={ref:.4f}  dif={diff:.4f}{marca}")

    PASTA_MODELOS.mkdir(parents=True, exist_ok=True)
    pacote = {
        "pipeline": pipeline,
        "features": colunas,
        "limiar": limiar,
        "versao": VERSAO,
        "algoritmo": config["algoritmo"],
        "hiperparametros": config["hiperparametros"],
        "desbalanceamento": config["desbalanceamento"],
    }
    joblib.dump(pacote, PASTA_MODELOS / "pms_modelo.joblib")
    (PASTA_MODELOS / "metricas_teste_final.json").write_text(
        json.dumps({k: round(v, 4) for k, v in metricas.items()}, indent=2),
        encoding="utf-8",
    )

    if divergencias:
        print(f"\nAtenção: {divergencias} diferem do relatório do 4A. Investigar antes de entregar.")
    else:
        print("\nAs métricas batem com o relatório do 4A.")
    print(f"Binário salvo em: {PASTA_MODELOS / 'pms_modelo.joblib'}")


if __name__ == "__main__":
    main()
