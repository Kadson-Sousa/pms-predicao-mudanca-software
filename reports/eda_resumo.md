# Análise exploratória — PMS (`requests`)

> Predição de Mudança de Software · CK0444 · UFC 2026.2

## 1. Visão geral da base

| Item | Valor |
|---|---:|
| Período do histórico no recorte | 13/02/2011 a 09/06/2026 |
| Último commit do repositório | 26/10/2026 |
| Eventos limpos | 2.690 (2.650 alterações reais) |
| Arquivos distintos nos eventos | 34 |
| Amostras na base (arquivo × data `T`) | **3.000** |
| Arquivos com ao menos uma amostra válida | **23** |
| Proporção de positivos | **43,3%** |

Cada linha da base é um par (arquivo, data de referência `T`). As variáveis descrevem o passado do arquivo e o rótulo diz se ele foi alterado nos 90 dias seguintes. A proporção geral de positivos mostra classes razoavelmente equilibradas, mas, como as seções seguintes mostram, essa média esconde uma variação grande ao longo do tempo.

> **Nota sobre as datas:** o histórico de alterações termina em 09/06/2026, mas o último commit do repositório é de 26/10/2026. Os commits finais não alteraram arquivos `.py` do pacote `requests/`, por isso não geram eventos. A última data de referência respeita o limite `último commit − 90 dias`.

---

## 2. Perfil das variáveis

| Variável | Média | Mediana | 75% | Máximo |
|---|---:|---:|---:|---:|
| `qtd_alteracoes_obs` | 4,76 | 1,0 | 4,0 | 221 |
| `qtd_alteracoes_30d` | 0,79 | 0,0 | 0,0 | 57 |
| `linhas_adicionadas_obs` | 38,63 | 3,0 | 19,0 | 2.019 |
| `linhas_removidas_obs` | 26,96 | 1,0 | 12,0 | 2.001 |
| `churn_obs` | 65,59 | 5,0 | 33,0 | 4.020 |
| `qtd_autores_obs` | 2,07 | 1,0 | 2,0 | 42 |
| `dias_desde_ultima_alteracao` | 264,61 | 114,0 | 368,5 | 1.942 |
| `idade_dias` | 2.550,55 | 2.478,5 | 3.810,0 | 5.640 |
| `qtd_alteracoes_total_ate_T` | 114,43 | 45,0 | 140,0 | 734 |
| `complexidade` | 43,13 | 8,0 | 67,0 | 201 |
| `nloc` | 145,76 | 60,0 | 260,0 | 720 |
| `token_count` | 973,30 | 404,0 | 1.847,0 | 4.466 |

**O que isso diz:**

- **Distribuições assimétricas.** Em quase todas as variáveis de atividade a média fica acima da mediana: poucas amostras concentram valores extremos.
- **O "silêncio recente" é comum.** Em `qtd_alteracoes_30d`, o percentil 75 é 0, ou seja, a maior parte das amostras não teve alteração nos 30 dias anteriores a `T`.
- **Arquivos pequenos e grandes convivem.** `complexidade`, `nloc` e `token_count` têm mediana bem abaixo da média, o que indica uma mistura de arquivos curtos e simples com arquivos grandes e complexos.
- **Arquivos antigos.** A idade mediana é de cerca de 6,8 anos.
- **Escalas muito diferentes.** As variáveis vão de 0 a milhares, então modelos sensíveis à escala precisarão de normalização.

---

## 3. Atividade do projeto ao longo do tempo

![Alterações por trimestre](figuras/01_alteracoes_por_trimestre.png)

**Leitura:**

- O maior volume foi em **2011Q3**, com 272 alterações em um único trimestre.
- No trimestre mais recente da série (2026Q2) foram 58 alterações.
- O gráfico mostra a mudança de fase do projeto: de desenvolvimento acelerado nos primeiros anos para um regime de manutenção mais esparsa, com possíveis retomadas.
- O eixo mostra apenas trimestres com pelo menos uma alteração, então períodos parados aparecem mais curtos do que realmente foram.

Essa mudança de ritmo torna a tarefa de prever alterações mais ou menos difícil conforme a época.

---

## 4. Como o rótulo muda no tempo

![Taxa de positivos por ano](figuras/02_taxa_rotulo_por_ano.png)

| Ano de `T` | % positivos | Amostras |
|---|---:|---:|
| 2011 | 100,0% | 48 |
| 2012 | 89,8% | 167 |
| 2013 | 73,6% | 182 |
| 2014 | 62,5% | 168 |
| 2015 | 54,8% | 168 |
| 2016 | 72,5% | 171 |
| 2017 | 50,7% | 203 |
| 2018 | 48,1% | 216 |
| 2019 | 27,8% | 234 |
| 2020 | 18,5% | 216 |
| 2021 | 26,4% | 216 |
| 2022 | 37,0% | 216 |
| 2023 | 25,5% | 216 |
| 2024 | 14,5% | 234 |
| 2025 | 18,1% | 216 |
| 2026 | 54,3% | 129 |

**Leitura:**

- A proporção de arquivos alterados nos 90 dias seguintes vai de 100% em 2011 até um mínimo de 15% em 2024, e chega a 54% em 2026. Acompanha a história do gráfico anterior.
- Os anos das pontas têm menos amostras (2011: 48; 2026: 129), então pesam menos na leitura.

### Diagnóstico do split temporal

| Partição | Amostras | Positivos | Taxa de positivos | Período das datas `T` |
|---|---:|---:|---:|---:|
| Treino | 2.295 | 1.126 | **49,1%** | 12/08/2011 a 11/05/2023 |
| Teste | 669 | 161 | **24,1%** | 09/08/2023 a 24/07/2026 |

(36 amostras ficaram de fora pela purga de 90 dias entre treino e teste.)

**Leitura:** a taxa de positivos vai de 49,1% no treino a 24,1% no teste (diferença de 25,0 pontos percentuais). Treino e teste vêm de fases diferentes do projeto, o que sugere uma possível **mudança de comportamento ao longo do tempo (*concept drift*)** ou efeito da composição das amostras. 

---

## 5. Quais arquivos mudam mais

![Arquivos mais alterados](figuras/03_top_arquivos.png)

**Leitura:**

- As alterações são **concentradas**: `models.py`, `sessions.py` e `utils.py` somam 52% das 2.650 alterações reais (734, 346 e 289, respectivamente).
- Os 15 arquivos do gráfico respondem por 93% do total.
- Os arquivos mais alterados tendem a ser também os maiores, o que ajuda a explicar a associação entre tamanho e mudança vista na próxima seção.

 Este gráfico descreve o **histórico**. Ele não garante que esses arquivos continuarão sendo os mais alterados no futuro.

---

## 6. Quais variáveis se associam ao rótulo

![Correlação com o rótulo](figuras/04_correlacao_rotulo.png)

| Variável | Correlação de Pearson |
|---|---:|
| `qtd_autores_obs` | +0,38 |
| `qtd_alteracoes_obs` | +0,29 |
| `token_count` | +0,24 |
| `qtd_alteracoes_30d` | +0,24 |
| `linhas_adicionadas_obs` | +0,23 |
| `nloc` | +0,22 |
| `complexidade` | +0,22 |
| `qtd_alteracoes_total_ate_T` | +0,22 |
| `churn_obs` | +0,20 |
| `linhas_removidas_obs` | +0,17 |
| `idade_dias` | -0,31 |
| `dias_desde_ultima_alteracao` | -0,31 |

**Leitura:**

- A associação positiva mais forte é de `qtd_autores_obs` (+0,38), e a negativa mais forte é de `dias_desde_ultima_alteracao` (-0,31),
- Nenhuma variável tem correlação forte isoladamente. Os sinais existem, mas são modestos.
- Variáveis de **atividade recente** (autores, alterações, linhas) e de **tamanho/complexidade** tendem a se associar positivamente com a chance de nova alteração: arquivos "vivos" e maiores mudam mais.
- Variáveis de **tempo** (tempo desde a última alteração e idade do arquivo) se associam negativamente: quanto mais parado e mais antigo, menor a chance de mudar. No caso de `idade_dias`, parte disso pode refletir o efeito do calendário visto na seção 4, já que arquivos "mais velhos" aparecem em datas em que o projeto estava mais calmo.

**Cuidados de leitura:**

1. A correlação de Pearson mede só relação **linear**, uma variável por vez, e não prova causalidade.
2. As variáveis de atividade (alterações, linhas, churn) são parecidas entre si e carregam informação repetida.
3. Como os dados são muito assimétricos, outliers podem influenciar o valor da correlação.
4. A correlação foi calculada sobre a base inteira, incluindo o período do teste. Ela serve para descrever os dados, não para escolher features.

---

*Figuras em `reports/figuras/`.*