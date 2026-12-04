# Model card: PMS (Predição de Mudança de Software), versão 1.1.0

## Visão geral
- **Tarefa:** para cada arquivo `.py` do pacote `requests` em uma data de referência T, prever se o arquivo sofrerá alteração real nos 90 dias seguintes.
- **Algoritmo:** Regressão Logística (C = 0,1, `class_weight="balanced"`), com pré-processamento dentro do mesmo pipeline (imputação pela mediana, log1p e padronização).
- **Treino:** 1.953 amostras, o mesmo bloco de treino da etapa 4A.
- **Limiar de decisão:** 0,23, escolhido na validação pelo maior F1. O valor padrão 0,5 é mantido como referência.
- **Binário:** `saida_4b/pms_modelo.joblib`, com o pipeline completo, a lista ordenada das 12 features, o limiar, a versão e os hiperparâmetros.

## Dados
- Base: `data/processed/base_pms_requests.csv` (3.000 amostras de 23 arquivos, 43,3% de positivos).
- Divisão (mesma da etapa 4A, 70/15/15 por data, com purga de 90 dias):
  - Treino: 1.953 amostras, até 15/02/2022 (menos 90 dias), 51,8% de positivos.
  - Validação: 432 amostras, 30,3% de positivos. Usada para escolher o limiar.
  - Teste: 507 amostras, a partir de 05/05/2024, 24,1% de positivos.
  - Purga: 108 amostras descartadas entre os blocos.
- O pré-processador é ajustado somente com o treino.

## Escolha do limiar
O limiar foi escolhido testando valores de 0,20 a 0,80, com passo de 0,01, e selecionando o que maximiza o F1 na validação. Em caso de empate, seria escolhido o valor mais próximo de 0,5.

| Limiar | F1 na validação |
|---|---|
| 0,20 | 0,512 |
| 0,23 (escolhido) | 0,535 |
| 0,25 | 0,528 |
| 0,30 | 0,502 |
| 0,50 | 0,234 |

A curva tem um pico estreito: entre 0,20 e 0,30 o F1 fica acima de 0,50, e acima de 0,35 cai rapidamente. A validação tem só 432 amostras, então o valor exato do limiar tem incerteza.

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

**Saída:** `predict_proba(X)[:, 1]` (probabilidade de alteração) e a classe, obtida com `probabilidade >= limiar`, onde `limiar` é o valor gravado no binário (0,23).

## Métricas no teste
Avaliado uma única vez, depois da escolha do limiar.

| Métrica | Limiar 0,5 (referência 4A) | Limiar 0,23 (escolhido) |
|---|---|---|
| ROC-AUC | 0,6289 | 0,6289 |
| PR-AUC | 0,3375 | 0,3375 |
| F1 | 0,3011 | 0,4123 |
| Precisão | 0,4375 | 0,3300 |
| Recall | 0,2295 | 0,5492 |

ROC-AUC e PR-AUC não dependem do limiar, então não mudam.

**Comparação com um baseline trivial** (prever "alterado" para todos os arquivos):

| | Validação | Teste |
|---|---|---|
| F1 do baseline trivial | 0,465 | 0,388 |
| F1 do modelo com limiar 0,23 | 0,535 | 0,412 |

No teste, o ganho de F1 sobre o baseline trivial é pequeno (cerca de 0,02). Na validação, ele é maior (cerca de 0,07). Isso mostra que o limiar melhora o equilíbrio entre precisão e recall, mas o modelo tem pouca capacidade de separar os dois grupos.

## Uso pretendido
Apoiar a priorização de revisão de arquivos de um projeto de software, com base no histórico de alterações. Não deve ser usado como critério único de decisão.

## Limitações conhecidas
- **Teste já visto:** o relatório da etapa 4A continha as métricas de teste antes desta etapa. Como o limiar foi escolhido na validação, o teste continua sendo usado uma única vez nesta etapa, mas não é totalmente independente das decisões de modelagem.
- **Escolha do limiar com pouca validação:** a validação tem 432 amostras, e a curva de F1 é estreita em torno do pico. Outro conjunto de validação poderia levar a um limiar diferente.
- **Ganho pequeno no teste:** o F1 no teste é próximo do baseline trivial, o que limita a utilidade prática do modelo.
- **Mudança de distribuição:** a taxa de positivos cai de 51,8% (treino) para 24,1% (teste). O desempenho em datas mais recentes pode ser diferente.
- **Um único repositório:** a base cobre apenas `psf/requests`. A generalização para outros projetos não foi testada.
- **Rótulo amplo:** a variável-alvo marca qualquer alteração real, sem distinguir correção de bug, funcionalidade ou refatoração.
- **Amostras não independentes:** datas de referência consecutivas compartilham janelas.
- **Métricas estáticas:** complexidade, nloc e tokens usam o último valor conhecido antes de T, não uma medida acumulada.

## Trabalho futuro
- Retreinar o modelo com treino mais validação (2.385 amostras). Isso exige uma nova forma de verificação, porque o conjunto de validação deixaria de ser independente do modelo.
