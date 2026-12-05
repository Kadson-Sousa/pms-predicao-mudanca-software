from pathlib import Path
from typing import List, Optional
import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

MODELO_PATH = Path("saida_4b/pms_modelo.joblib")

app = FastAPI(
    title="API PMS — Predição de Mudança de Software",
    description="Serviço de predição de alteração de arquivos Python (psf/requests) nos próximos 90 dias.",
    version="1.0.0",
)

if not MODELO_PATH.exists():
    raise RuntimeError(f"Artefato do modelo não encontrado em: {MODELO_PATH}")

pacote_modelo = joblib.load(MODELO_PATH)
pipeline = pacote_modelo["pipeline"]
FEATURES: List[str] = pacote_modelo["features"]
LIMIAR: float = float(pacote_modelo["limiar"])


class MetricasArquivoInput(BaseModel):
    arquivo: Optional[str] = Field(
        default=None,
        description="Identificador opcional do arquivo (não utilizado como feature pelo modelo).",
    )
    qtd_alteracoes_obs: int = Field(..., ge=0, description="Alterações reais nos 180 dias anteriores a T.")
    qtd_alteracoes_30d: int = Field(..., ge=0, description="Alterações reais nos 30 dias anteriores a T.")
    linhas_adicionadas_obs: int = Field(..., ge=0, description="Soma de linhas adicionadas em 180 dias.")
    linhas_removidas_obs: int = Field(..., ge=0, description="Soma de linhas removidas em 180 dias.")
    churn_obs: int = Field(..., ge=0, description="Soma de linhas adicionadas e removidas em 180 dias.")
    qtd_autores_obs: int = Field(..., ge=0, description="Autores distintos nos 180 dias anteriores.")
    dias_desde_ultima_alteracao: float = Field(..., ge=0, description="Dias desde a última alteração anterior a T.")
    idade_dias: float = Field(..., ge=0, description="Idade do arquivo em dias até T.")
    qtd_alteracoes_total_ate_T: int = Field(..., ge=0, description="Total acumulado de alterações antes de T.")
    complexidade: float = Field(..., ge=0, description="Última complexidade ciclomática conhecida antes de T.")
    nloc: float = Field(..., ge=0, description="Último número de linhas de código não vazias antes de T.")
    token_count: float = Field(..., ge=0, description="Última contagem de tokens conhecida antes de T.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "arquivo": "requests/sessions.py",
                    "qtd_alteracoes_obs": 13,
                    "qtd_alteracoes_30d": 0,
                    "linhas_adicionadas_obs": 61,
                    "linhas_removidas_obs": 57,
                    "churn_obs": 118,
                    "qtd_autores_obs": 3,
                    "dias_desde_ultima_alteracao": 82,
                    "idade_dias": 180,
                    "qtd_alteracoes_total_ate_T": 13,
                    "complexidade": 0.0,
                    "nloc": 2.0,
                    "token_count": 8.0,
                }
            ]
        }
    }


class PredicaoOutput(BaseModel):
    arquivo: Optional[str] = None
    probabilidade: float
    limiar_aplicado: float
    alterou_proximo_periodo: int
    classificacao: str


@app.get("/health", tags=["Monitoramento"])
def health_check():
    return {
        "status": "ok",
        "modelo_carregado": True,
        "limiar": LIMIAR,
        "total_features": len(FEATURES),
    }


@app.post("/predict", response_model=PredicaoOutput, tags=["Predição"])
def prever_mudanca(dados: MetricasArquivoInput):
    try:
        payload = dados.model_dump()
        df_entrada = pd.DataFrame([payload])[FEATURES]
        probabilidade = float(pipeline.predict_proba(df_entrada)[:, 1][0])
        classe = int(probabilidade >= LIMIAR)

        return PredicaoOutput(
            arquivo=dados.arquivo,
            probabilidade=round(probabilidade, 4),
            limiar_aplicado=LIMIAR,
            alterou_proximo_periodo=classe,
            classificacao="Alteração prevista (90d)" if classe == 1 else "Estável (sem alteração prevista)",
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erro ao processar predição: {str(exc)}")