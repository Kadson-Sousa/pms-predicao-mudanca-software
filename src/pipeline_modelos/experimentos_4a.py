"""
Etapa 4A - Experimentos e escolha do modelo campeão (PMS - psf/requests).

ONDE COLOCAR: src/pipeline_modelos/experimentos_4a.py
COMO RODAR (a partir da pasta raiz PMS, depois do Módulo 1 ter gerado a base):
    python src/pipeline_modelos/experimentos_4a.py

ENTRADA : data/processed/base_pms_requests.csv   (saída do Módulo 1)
SAÍDA   : saida_4a/resultados_validacao.csv, champion.yaml, preprocessador.joblib

Decisões alinhadas ao README do Módulo 1:
- Cada linha é um par (arquivo, data_referencia T); o rótulo olha 90 dias à frente.
- `arquivo` é só identificador (caminho canônico pode ser posterior a T): NÃO é feature.
- O split é feito por DATA (todas as linhas de um mesmo T ficam do mesmo lado) e
  com PURGA de 90 dias, para a janela do rótulo do treino não invadir a validação/teste.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (f1_score, precision_score, recall_score,
                             roc_auc_score, average_precision_score)
from sklearn.model_selection import RandomizedSearchCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

# ===================== CONFIGURAÇÃO =====================
CSV_PATH = Path("data/processed/base_pms_requests.csv")
COL_ALVO = "alterou_proximo_periodo"
COL_TEMPO = "data_referencia"
COLS_IGNORAR = ["arquivo"]        # identificador, não é feature
PURGA_DIAS = 90                   # = horizonte do rótulo (--rotulo-dias)
FRACAO_TREINO, FRACAO_VAL = 0.70, 0.15   # proporção das DATAS (o resto é teste)
SEMENTE = 42
N_ITER_BUSCA = 15
N_FOLDS_CV = 3
PASTA_SAIDA = Path("saida_4a")
# =========================================================

PASTA_SAIDA.mkdir(exist_ok=True)


def carregar_dados():
    if not CSV_PATH.exists():
        raise FileNotFoundError(
            f"{CSV_PATH} não encontrado. Rode antes o Módulo 1 "
            "(python src/pipeline_dados/main.py) a partir da pasta raiz PMS.")
    return pd.read_csv(CSV_PATH, parse_dates=[COL_TEMPO])


def split_temporal(df):
    """Treino < validação < teste, cortando por DATA e aplicando purga de 90 dias.

    Purga: remove do bloco anterior as amostras com T > corte - 90 dias, pois o rótulo
    delas olha para o futuro até T+90 e invadiria o bloco seguinte.
    """
    datas = np.sort(df[COL_TEMPO].unique())
    corte_val = datas[int(FRACAO_TREINO * len(datas))]
    corte_teste = datas[int((FRACAO_TREINO + FRACAO_VAL) * len(datas))]
    purga = pd.Timedelta(days=PURGA_DIAS)
    t = df[COL_TEMPO]
    treino = df[t < corte_val - purga]
    val = df[(t >= corte_val) & (t < corte_teste - purga)]
    teste = df[t >= corte_teste]
    print(f"Corte validação: {pd.Timestamp(corte_val).date()} | corte teste: {pd.Timestamp(corte_teste).date()}")
    print(f"Descartadas pela purga: {len(df) - len(treino) - len(val) - len(teste)} amostras")
    return treino, val, teste


def folds_temporais(df_treino, n_folds=N_FOLDS_CV):
    """CV com janela expansiva, por data e com purga (para o RandomizedSearchCV)."""
    datas = np.sort(df_treino[COL_TEMPO].unique())
    blocos = np.array_split(datas, n_folds + 1)
    t = df_treino[COL_TEMPO].to_numpy()
    purga = np.timedelta64(PURGA_DIAS, "D")
    for i in range(1, n_folds + 1):
        ini_val = blocos[i][0]
        idx_tr = np.where(t < ini_val - purga)[0]
        idx_va = np.where(np.isin(t, blocos[i]))[0]
        if len(idx_tr) and len(idx_va):
            yield idx_tr, idx_va


def avaliar(modelo, X, y):
    """Régua única: todo modelo passa por aqui."""
    p = modelo.predict_proba(X)[:, 1]
    pred = (p >= 0.5).astype(int)
    return {"f1": f1_score(y, pred, zero_division=0),
            "precision": precision_score(y, pred, zero_division=0),
            "recall": recall_score(y, pred, zero_division=0),
            "roc_auc": roc_auc_score(y, p),
            "pr_auc": average_precision_score(y, p)}


def valor_yaml(v):
    return "null" if v is None else v


def main():
    df = carregar_dados()
    tr, va, te = split_temporal(df)
    colunas_x = [c for c in df.columns if c not in [COL_ALVO, COL_TEMPO, *COLS_IGNORAR]]
    print(f"Features ({len(colunas_x)}): {colunas_x}")
    tr = tr.sort_values(COL_TEMPO).reset_index(drop=True)
    X_tr, y_tr = tr[colunas_x], tr[COL_ALVO]
    X_va, y_va = va[colunas_x], va[COL_ALVO]
    X_te, y_te = te[colunas_x], te[COL_ALVO]
    print(f"Treino={len(tr)}  Validação={len(va)}  Teste={len(te)}")
    print(f"% positivos -> treino: {y_tr.mean():.1%} | validação: {y_va.mean():.1%} | teste: {y_te.mean():.1%}")

    # Pré-processamento ajustado SOMENTE no treino. Todas as features são >= 0 e
    # assimétricas (contagens, dias, linhas), então log1p antes de padronizar ajuda.
    pre = ColumnTransformer([("num", Pipeline([
        ("imp", SimpleImputer(strategy="median")),
        ("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
        ("sc", StandardScaler())]), colunas_x)])
    pre.fit(X_tr)
    joblib.dump(pre, PASTA_SAIDA / "preprocessador.joblib")

    candidatos = {
        "dummy": (DummyClassifier(strategy="prior"), None),
        "regressao_logistica": (
            LogisticRegression(max_iter=1000, class_weight="balanced"),
            {"clf__C": [0.01, 0.1, 1, 10]}),
        "random_forest": (
            RandomForestClassifier(class_weight="balanced", random_state=SEMENTE, n_jobs=-1),
            {"clf__n_estimators": [100, 200, 400], "clf__max_depth": [3, 5, 10, None],
             "clf__min_samples_leaf": [1, 5, 10, 20]}),
        "gradient_boosting": (
            HistGradientBoostingClassifier(class_weight="balanced", random_state=SEMENTE),
            {"clf__learning_rate": [0.03, 0.1, 0.3], "clf__max_depth": [2, 3, 5],
             "clf__max_iter": [100, 200, 400], "clf__min_samples_leaf": [10, 20, 50]}),
    }

    resultados, ajustados, params = [], {}, {}
    for nome, (clf, grade) in candidatos.items():
        pipe = Pipeline([("pre", pre), ("clf", clf)])
        if grade:
            tamanho = int(np.prod([len(v) for v in grade.values()]))
            busca = RandomizedSearchCV(pipe, grade, n_iter=min(N_ITER_BUSCA, tamanho),
                                       scoring="average_precision",
                                       cv=list(folds_temporais(tr)),
                                       random_state=SEMENTE, n_jobs=-1)
            busca.fit(X_tr, y_tr)
            pipe = busca.best_estimator_
            params[nome] = {k.replace("clf__", ""): v for k, v in busca.best_params_.items()}
        else:
            pipe.fit(X_tr, y_tr)
            params[nome] = {}
        ajustados[nome] = pipe
        m = avaliar(pipe, X_va, y_va)
        resultados.append({"modelo": nome, **m})
        print(f"{nome:22s} F1={m['f1']:.3f}  PR-AUC={m['pr_auc']:.3f}  ROC-AUC={m['roc_auc']:.3f}")

    tabela = pd.DataFrame(resultados).sort_values("pr_auc", ascending=False)
    tabela.round(4).to_csv(PASTA_SAIDA / "resultados_validacao.csv", index=False)

    # Campeão escolhido na VALIDAÇÃO (nunca no teste); teste usado uma única vez.
    campeao = tabela.iloc[0]["modelo"]
    print(f"\nCampeão (maior PR-AUC na validação): {campeao}")
    m_teste = avaliar(ajustados[campeao], X_te, y_te)
    print("Métricas do campeão no TESTE:", {k: round(v, 3) for k, v in m_teste.items()})

    with open(PASTA_SAIDA / "champion.yaml", "w", encoding="utf-8") as f:
        f.write(f"algoritmo: {campeao}\nhiperparametros:\n")
        for k, v in params[campeao].items():
            f.write(f"  {k}: {valor_yaml(v)}\n")
        f.write("desbalanceamento: class_weight=balanced\nlimiar: 0.5\n")
        f.write(f"colunas_entrada: {colunas_x}\nmetricas_teste:\n")
        for k, v in m_teste.items():
            f.write(f"  {k}: {v:.4f}\n")
    print(f"\nArquivos salvos em ./{PASTA_SAIDA}/")


if __name__ == "__main__":
    main()
