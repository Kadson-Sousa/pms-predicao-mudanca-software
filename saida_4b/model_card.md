# Model card: PMS (Predição de Mudança de Software), versão 1.0.0

## Visão geral
- **Tarefa:** para cada arquivo `.py` do pacote `requests` em uma data de referência T, prever se o arquivo sofrerá alteração real nos 90 dias seguintes.
- **Algoritmo:** Regressão Logística (C = 0,1, `class_weight="balanced"`), com pré-processamento dentro do mesmo pipeline (imputação pela mediana, log1p e padronização).
- **Limiar de decisão:** 0,5.
- **Binário:** `saida_4b/pms_modelo.joblib`, com o pipeline completo, a lista ordenada das 12 features, o limiar, a versão e os hiperparâmetros.

## Dados
- Base: `data/processed/base_pms_requests.csv` (3.000 amostras de 23 arquivos, 43,3% de positivos).
- Divisão (mesma da etapa 4A, 70/15/15 por data, com purga de 90 dias):
  - Treino: 1.953 amostras, até 15/02/2022 (menos 90 dias), 51,8% de positivos.
  - Validação: 432 amostras, 30,3% de positivos (usada na escolha do campeão).
  - Teste: 507 amostras, a partir de 05/05/2024, 24,1% de positivos.
  - Purga: 108 amostras descartadas entre os blocos.
- O pré-processador é ajustado somente com o treino.

## Features (contrato de entrada)
Todas são numéricas e não negativas. O pipeline trata ausências pela mediana do treino.

| Feature | Unidade | Descrição |
|---|---|---|
| qtd_alteracoes_obs | contagem | Alterações reais nos 180 dias antes de T |
| qtd_alteracoes_30d | contagem | Alterações reais nos 30 dias antes de T |
| linhas_adicionadas_obs | linhas | Linhas adicionadas na janela de 180 dias |
| linhas_removidas_obs | linhas | Linhas removidas na janela de 180 dias |
| churn_obs | linhas | Soma de adicionadas e removidas na janela de 180 dias |
| qtd_autores_obs | contagem | Autores distintos na janela de 180 dias |
| dias_desde_ultima_alteracao | dias | Dias desde a última alteração real antes de T |
| idade_dias | dias | Tempo entre a existência do arquivo e T |
| qtd_alteracoes_total_ate_T | contagem | Alterações reais acumuladas até T |
| complexidade | contagem | Último valor conhecido de complexidade ciclomática antes de T |
| nloc | linhas | Último valor conhecido de linhas de código antes de T |
| token_count | contagem | Último valor conhecido de tokens antes de T |

A coluna `arquivo` não é feature. É só identificador.

**Saída:** `predict_proba(X)[:, 1]` (probabilidade de alteração) e a classe, obtida com `probabilidade >= limiar`.

## Métricas no teste
Avaliado uma única vez. Os valores são idênticos aos do relatório da etapa 4A.

| Métrica | Valor |
|---|---|
| ROC-AUC | 0,6289 |
| PR-AUC | 0,3375 |
| F1 (limiar 0,5) | 0,3011 |
| Precisão (limiar 0,5) | 0,4375 |
| Recall (limiar 0,5) | 0,2295 |

O piso de comparação no teste é a taxa de positivos, 0,241. O PR-AUC de 0,338 indica ganho sobre o acaso, mas moderado.

## Uso pretendido
Apoiar a priorização de revisão de arquivos de um projeto de software, com base no histórico de alterações. Não deve ser usado como critério único de decisão.

## Limitações conhecidas
- **Teste já visto:** o relatório da etapa 4A continha as métricas de teste antes do treino final. O teste não é totalmente independente das decisões de modelagem.
- **Mudança de distribuição:** a taxa de positivos cai de 51,8% (treino) para 24,1% (teste). O desempenho em datas mais recentes pode ser diferente.
- **Baixo recall com limiar 0,5:** o modelo deixa de identificar muitos arquivos alterados.
- **Um único repositório:** a base cobre apenas `psf/requests`. A generalização para outros projetos não foi testada.
- **Rótulo amplo:** a variável-alvo marca qualquer alteração real, sem distinguir correção de bug, funcionalidade ou refatoração.
- **Amostras não independentes:** datas de referência consecutivas compartilham janelas.
- **Métricas estáticas:** complexidade, nloc e tokens usam o último valor conhecido antes de T, não uma medida acumulada.

## Pendências
- Decidir se o campeão será retreinado com treino mais validação. Esta versão foi treinada só com o treino.
- Se o limiar for ajustado, a escolha deve ser feita na validação e registrada aqui e no `champion.yaml`.
