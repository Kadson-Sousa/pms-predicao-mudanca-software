from fastapi.testclient import TestClient
from src.servico.api import app

client = TestClient(app)


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["modelo_carregado"] is True
    assert body["total_features"] == 12


def test_predict_valido():
    payload = {
        "arquivo": "requests/api.py",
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
    response = client.post("/predict", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert 0.0 <= body["probabilidade"] <= 1.0
    assert body["alterou_proximo_periodo"] in (0, 1)
    assert body["arquivo"] == "requests/api.py"


def test_predict_valor_negativo_invalido():
    payload = {
        "qtd_alteracoes_obs": -5,  # Inválido: feature não pode ser negativa
        "qtd_alteracoes_30d": 0,
        "linhas_adicionadas_obs": 10,
        "linhas_removidas_obs": 5,
        "churn_obs": 15,
        "qtd_autores_obs": 1,
        "dias_desde_ultima_alteracao": 10,
        "idade_dias": 100,
        "qtd_alteracoes_total_ate_T": 5,
        "complexidade": 2.0,
        "nloc": 20.0,
        "token_count": 100.0,
    }
    response = client.post("/predict", json=payload)
    assert response.status_code == 422


def test_predict_campo_faltando():
    response = client.post("/predict", json={"qtd_alteracoes_obs": 5})
    assert response.status_code == 422