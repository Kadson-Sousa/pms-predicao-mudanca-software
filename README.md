# PMS — Predição de Mudança de Software

Trabalho final de Engenharia de Sistemas Inteligentes (CK0444, UFC, 2026.2).

##**Equipe:**

Kadson Rodrigues de Sousa - 567988

Francisco Irlisson Ferreira Dias - 581523

Sandy Almir Bonfim - 566604

Jorge Leão Salgado Neto - 542457

Patrícia Freire Songo - 571421


**Problema:** para cada arquivo Python do pacote `requests` do repositório
[`psf/requests`](https://github.com/psf/requests), em uma data de referência `T`,
prever se o arquivo sofrerá uma alteração real nos 90 dias seguintes. As variáveis
explicativas são calculadas usando somente informações disponíveis antes de `T`.

## Módulo 1: Pipeline de Dados

### 1. Como executar

Execute os comandos a partir da pasta raiz `PMS`.

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python src/pipeline_dados/main.py
python -m pytest tests/ -v
```

### Linux/macOS

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/pipeline_dados/main.py
python -m pytest tests/ -v
```

O pipeline executa, em sequência:

1. **Extração:** clona `psf/requests` se necessário, percorre o histórico Git com PyDriller e salva os eventos brutos e os metadados.
2. **Limpeza e tratamento:** normaliza caminhos, trata renomeações, constrói as janelas temporais, calcula as métricas e o rótulo, valida e salva a base.
3. **Análise exploratória:** gera um resumo Markdown e quatro gráficos em `reports/`.

O comando de testes aponta explicitamente para `tests/` para evitar que o pytest descubra, por engano, os testes internos do repositório Requests que foi clonado em `data/raw/requests/`.

### Reproduzir uma extração em um commit específico

A extração registra o hash do commit em `data/raw/metadados_extracao.json`, no campo `head`.
Para repetir a execução com o mesmo estado do repositório, copie esse hash e execute:

```powershell
python src/pipeline_dados/main.py --commit HASH_DO_COMMIT
```

O parâmetro `--commit` faz checkout desse commit antes de extrair os eventos. Sem ele, a execução usa o estado atual do clone disponível (ou clona a versão atual do repositório).

Outras opções:

- `--pular-extracao`: reutiliza `data/raw/eventos_brutos_requests.csv`; exige que esse arquivo já exista.
- `--obs-dias 180`: altera a duração da janela de observação.
- `--rotulo-dias 90`: altera o horizonte futuro do rótulo.
- `--passo-dias 30`: altera o intervalo entre datas de referência.
- `--sem-eda`: não gera relatório nem gráficos.


## 2. O que é selecionado e o que fica de fora

| Decisão | Critério aplicado | Justificativa |
|---|---|---|
| Repositório | `https://github.com/psf/requests` | Projeto público, escrito em Python e com histórico Git suficientemente longo para formar janelas passadas e futuras. |
| Arquivos | Somente arquivos `.py` dentro de `requests/` | O alvo é a mudança do código-fonte do pacote. Testes, documentação, configuração e scripts têm dinâmicas diferentes e não representam o alvo definido. |
| Código vendorizado | Exclui `requests/packages/` | É código de terceiros incorporado ao repositório; suas mudanças podem refletir atualização de dependência, e não manutenção do código próprio do pacote. |
| Layouts históricos | Considera `requests/` e `src/requests/` | O projeto mudou a localização do pacote. A remoção do prefixo `src/` permite reconhecer o mesmo caminho lógico nos dois layouts. |
| Renomeações | Liga o caminho antigo ao caminho novo e preserva a identidade histórica | Evita tratar uma renomeação como se fosse necessariamente o nascimento de outro arquivo. O campo `arquivo` da base funciona como identificador canônico após a resolução; portanto, não deve ser usado como uma feature preditiva. |
| Renomeação pura | Não conta como alteração real quando não há linhas adicionadas nem removidas | Uma simples movimentação/renomeação sem mudança no conteúdo não é o evento que se deseja prever. |
| Exclusões | Evento `DELETE` não é contado como alteração real; amostras cujo arquivo é removido dentro do horizonte do rótulo são descartadas | Depois da remoção, não há arquivo existente para observar no restante do horizonte. Tratar isso como negativo ou positivo misturaria “ser alterado” com “deixar de existir”. |
| Métricas ausentes | Não transforma `complexidade`, `nloc` ou `token_count` ausentes em zero; usa o último valor conhecido antes de `T`. Se nunca houve valor conhecido, descarta a amostra | Ausência de medição não significa que a métrica seja zero. O preenchimento para frente é feito dentro do histórico do arquivo e sem consultar eventos em `T` ou depois. |
| Commits de merge | Mantém o comportamento padrão do PyDriller | As alterações são representadas pelos commits que as introduziram; a extração não tenta contabilizar novamente o conteúdo de merges. |

### 34 arquivos nos eventos e 23 na base: por que os números diferem?

São contagens de etapas diferentes:

- **34 arquivos**: arquivos distintos que aparecem nos eventos depois da normalização e da resolução de renomeações.
- **23 arquivos**: arquivos que produziram pelo menos uma linha válida na base final, isto é, ao menos uma combinação `(arquivo, T)` que passou por todos os critérios de elegibilidade.

Para uma amostra entrar na base, o arquivo precisa existir em `T`, ter uma data de referência válida dentro do histórico, não ser removido durante `[T, T + 90 dias)` e possuir as três métricas estáticas disponíveis antes de `T`. Portanto, um arquivo pode aparecer no histórico de eventos e ainda assim não produzir amostras válidas.

O resumo `data/processed/resumo_base.json` registra a auditoria por arquivo: quantidade de arquivos com eventos, quantidade com amostras válidas, arquivos sem amostras válidas e motivo/contagens por arquivo. 

As contagens de descarte em `descartes` são de **amostras/linhas**, não necessariamente de arquivos únicos. Na execução final do pipeline, foram descartadas 24 amostras por remoção do arquivo durante a janela do rótulo e nenhuma amostra por ausência de métricas estáticas. Esses resultados estão registrados em `data/processed/resumo_base.json`, na seção `descartes`.

## 3. Construção das amostras

Cada linha da base representa um par **(arquivo, data de referência `T`)**.

- A primeira data de referência ocorre após existir histórico suficiente para observar os 180 dias anteriores ao ponto `T`.
- As datas de referência avançam em intervalos de 30 dias.
- A última data de referência é limitada a `último_commit − 90 dias`, para que todo o horizonte futuro do rótulo esteja coberto pelo histórico.
- Só entram arquivos existentes na data `T`.
- A janela de observação é `[T − 180 dias, T)`: inclui o início e exclui `T`.
- A janela do rótulo é `[T, T + 90 dias)`: inclui `T` e exclui o limite final.

**Rótulo `alterou_proximo_periodo`:**

- `1`: existe pelo menos uma alteração real do arquivo dentro da janela futura.
- `0`: não existe alteração real dentro da janela futura.
- Amostras com remoção do arquivo dentro dessa janela são descartadas, pois o desfecho fica ambíguo para a tarefa definida.

A grade de datas é comum ao histórico, mas a amostra só é criada quando o arquivo está vivo em `T`. O código também descarta amostras sem valor conhecido para alguma das três métricas estáticas.

## 4. Dicionário de dados da base

Arquivo gerado: `data/processed/base_pms_requests.csv`.

Cada linha é uma amostra `(arquivo, data_referencia)`. A base contém 15 colunas: dois identificadores, 12 features e o rótulo.

| Coluna | Tipo / unidade | Definição |
|---|---|---|
| `arquivo` | texto | Identificador canônico do arquivo após resolver renomeações. |
| `data_referencia` | data | Instante `T` em que a previsão seria feita. |
| `qtd_alteracoes_obs` | contagem | Número de eventos de alteração real nos 180 dias anteriores a `T`. |
| `qtd_alteracoes_30d` | contagem | Número de eventos de alteração real nos 30 dias anteriores a `T`. |
| `linhas_adicionadas_obs` | linhas | Soma das linhas adicionadas nos eventos de alteração real da janela de 180 dias. |
| `linhas_removidas_obs` | linhas | Soma das linhas removidas nos eventos de alteração real da janela de 180 dias. |
| `churn_obs` | linhas | Soma de `linhas_adicionadas_obs` e `linhas_removidas_obs`; representa o volume total de linhas modificadas na janela. |
| `qtd_autores_obs` | contagem | Número de autores distintos associados às alterações reais na janela de 180 dias. |
| `dias_desde_ultima_alteracao` | dias | Diferença entre `T` e a data da última alteração real anterior a `T`. Se não houver alteração real anterior, o código usa a idade do arquivo como valor inicial. |
| `idade_dias` | dias | Tempo entre o primeiro evento que marca a existência do arquivo e `T`. |
| `qtd_alteracoes_total_ate_T` | contagem | Número acumulado de alterações reais anteriores a `T`, desde o início do histórico disponível para o arquivo. |
| `complexidade` | contagem | Último valor de complexidade ciclomática conhecido antes de `T`, obtido pelo PyDriller/Lizard. |
| `nloc` | linhas | Último número de linhas de código não vazias conhecido antes de `T`. |
| `token_count` | contagem | Última contagem de tokens conhecida antes de `T`. |
| `alterou_proximo_periodo` | binário (0/1) | Variável-alvo: indica se houve alteração real em `[T, T + 90 dias)`. Não é uma feature. |

As três métricas estáticas (`complexidade`, `nloc`, `token_count`) são valores do último evento disponível antes de `T`, e não somas acumuladas na janela. As métricas de mudança terminadas em `_obs` usam a janela de 180 dias. `qtd_alteracoes_30d` usa somente os 30 dias imediatamente anteriores a `T`.

A complexidade ciclomática foi utilizada como uma métrica estática do arquivo, considerando o último valor conhecido antes da data de referência T. Optou-se por essa abordagem para representar a complexidade estrutural atual do código no momento da previsão, em vez de acumular valores de complexidade de diferentes versões do arquivo ao longo da janela de observação. Essa decisão evita somar medições de versões distintas do mesmo código.

## 5. Limpeza, tratamento e validações

A implementação está em `src/pipeline_dados/limpeza.py`:

1. Remove linhas duplicadas.
2. Normaliza caminhos e datas; descarta registros sem data ou caminho válido.
3. Filtra novamente os arquivos para manter apenas o pacote Python escolhido.
4. Converte contagens de linhas para valores numéricos; valores ausentes nessas contagens são tratados como zero porque representam ausência de linhas reportadas no evento.
5. Mantém métricas estáticas ausentes como ausentes; não as confunde com zero.
6. Resolve a identidade histórica das renomeações.
7. Constrói features usando somente eventos anteriores a `T` e o rótulo usando somente a janela futura.
8. Descarta amostras ambíguas por remoção e amostras sem métricas estáticas disponíveis.
9. Valida rótulo binário, ausência de valores ausentes nas features, valores não negativos e unicidade de `(arquivo, data_referencia)`.

Os testes automatizados em `tests/test_pipeline.py` cobrem normalização/filtro, extração de eventos, renomeação, ausência de vazamento temporal, descarte por remoção e separação temporal.

## 6. Controle de vazamento e separação temporal

Nenhuma feature pode usar informação de data igual ou posterior a `T`. O rótulo, ao contrário, é calculado no futuro. Essa separação é intencional: no momento de previsão, o futuro ainda não é conhecido.

A divisão usada na modelagem é a do Módulo 2, descrita na etapa 4A: 70% das datas para treino, 15% para validação e 15% para teste, com purga de 90 dias entre os blocos.

## 7. Análise exploratória: como ler os quatro gráficos

Os gráficos são gerados em `reports/figuras/`:

1. **`01_alteracoes_por_trimestre.png` — alterações por trimestre:** mostra a atividade histórica do pacote. Picos podem corresponder a releases, refatorações ou períodos de manutenção intensa.
2. **`02_taxa_rotulo_por_ano.png` — taxa de positivos por ano:** mostra como a frequência de arquivos alterados nos 90 dias seguintes varia ao longo do tempo. Variações são importantes para entender a diferença entre treino e teste.
3. **`03_top_arquivos.png` — arquivos mais alterados:** mostra os 15 arquivos com maior número de alterações reais. É uma descrição do histórico, não uma afirmação de que esses arquivos necessariamente terão maior probabilidade futura.
4. **`04_correlacao_rotulo.png` — correlação de Pearson:** mostra associação linear individual entre cada feature e o rótulo. 

O relatório `reports/eda_resumo.md` é gravado em UTF-8. No Windows PowerShell, se os acentos aparecerem incorretos ao exibir o arquivo, leia-o explicitamente com:

```powershell
Get-Content .\reports\eda_resumo.md -Encoding UTF8
```

## 8. Arquivos gerados

| Caminho | Conteúdo |
|---|---|
| `data/raw/eventos_brutos_requests.csv` | Eventos extraídos do histórico Git, antes da limpeza. |
| `data/raw/metadados_extracao.json` | URL, hash `HEAD`, datas e contagens da extração. |
| `data/processed/eventos_limpos_requests.csv` | Eventos normalizados e tratados, incluindo a indicação de alteração real. |
| `data/processed/base_pms_requests.csv` | Base final de aprendizado, com features e rótulo. |
| `data/processed/resumo_base.json` | Parâmetros, contagens, descartes e auditoria por arquivo. |
| `reports/eda_resumo.md` | Resumo estatístico e diagnóstico do split temporal. |
| `reports/figuras/*.png` | Quatro gráficos da análise exploratória. |

O clone Git em `data/raw/requests/` é reobtido pelo pipeline e fica fora do versionamento. Os CSVs, metadados, relatório e gráficos gerados podem ser versionados para registrar a entrega e permitir inspeção dos resultados.

## 9. Limitações conhecidas

- O histórico disponível do repositório limita o período em que é possível construir amostras com janelas passadas e futuras completas.
- Datas de referência consecutivas compartilham parte das janelas; as amostras não são independentes.
- Os parâmetros de 180 dias de observação, 90 dias de rótulo e 30 dias de passo são escolhas metodológicas do grupo, não valores universais.
- A variável-alvo indica ocorrência de alteração, mas não distingue correção de bug, funcionalidade, refatoração ou manutenção.
- A complexidade, NLOC e tokens representam a última medição conhecida antes de `T`; não são medidas acumuladas de complexidade durante os 180 dias.
- A resolução de renomeações usa um caminho canônico para manter a identidade histórica. Como esse nome pode ser posterior à data `T`, o caminho é identificador e não deve ser incluído entre as features do modelo.
- Diferenças de distribuição entre períodos podem reduzir a generalização do modelo para datas mais recentes.
- A definição de alteração real considera qualquer evento que não seja `DELETE` nem renomeação pura. Por isso, 1 evento do tipo `UNKNOWN` (`requests/sessions.py`, 10/06/2017), sem linhas adicionadas ou removidas, é contado como alteração real. O efeito sobre a base é desprezível (1 em 2650 alterações reais), e o grupo manteve a regra para não alterar a execução já validada.

---

# Módulo 2: Pipeline de Modelos

O Módulo 2 escolhe e treina o modelo que prevê, para cada arquivo, se ele será alterado nos 90 dias seguintes. Ele está dividido em duas etapas: a **4A** escolhe o campeão, e a **4B** gera o binário que será usado pela API.

As duas etapas usam a mesma divisão de dados: 70% das datas para treino, 15% para validação e 15% para teste, com purga de 90 dias entre os blocos. 

## Etapa 4A: experimentos e escolha do campeão

### O que a 4A faz

A 4A parte da base do Módulo 1 (`data/processed/base_pms_requests.csv`), compara modelos candidatos e escolhe o campeão. A escolha é feita só com dados de validação. O teste é usado uma única vez, para registrar o desempenho final.

### Decisões da equipe

| Decisão | Critério aplicado | Justificativa |
|---|---|---|
| Variáveis de entrada | As 12 features do dicionário de dados. A coluna `arquivo` fica de fora | O caminho canônico resolve renomeações e pode ser posterior a `T`, então é identificador, não feature. |
| Divisão dos dados | 70% das datas para treino, 15% para validação e 15% para teste | Várias linhas compartilham o mesmo `T`. Dividir por data impede que o mesmo `T` apareça em dois blocos. |
| Purga temporal | Remove, do bloco anterior, as amostras com `T` a menos de 90 dias do corte | O rótulo olha até `T + 90 dias`. Sem a purga, o rótulo do treino invadiria o bloco seguinte. |
| Pré-processamento | Imputação pela mediana, `log1p` e padronização, ajustados só no treino | As features são contagens, dias e linhas, não negativas e muito assimétricas. Ajustar só no treino evita vazamento. |
| Métrica principal | PR-AUC na validação | A classe positiva (arquivo alterado) não é majoritária, e a acurácia engana. F1, precisão, recall e ROC-AUC são apoio. |
| Desbalanceamento | `class_weight="balanced"` nos modelos que aceitam | Compensa a diferença de frequência entre as classes sem alterar a base. |
| Ajuste de hiperparâmetros | Busca aleatória com validação cruzada temporal, usando só o treino | Respeita a ordem do tempo e usa a mesma métrica da escolha do campeão. |
| Escolha do campeão | Maior PR-AUC na validação | O teste não participa da escolha. |

### Divisão resultante

| Bloco | Amostras | Taxa de positivos | Período |
|---|---|---|---|
| Treino | 1.953 | 51,8% | até 15/02/2022, menos 90 dias |
| Validação | 432 | 30,3% | de 15/02/2022 até 05/05/2024, menos 90 dias |
| Teste | 507 | 24,1% | a partir de 05/05/2024 |
| Descartadas pela purga | 108 | - | - |

### Candidatos e resultados na validação

Fonte: `saida_4a/resultados_validacao.csv`.

| Modelo | F1 | Precisão | Recall | ROC-AUC | PR-AUC |
|---|---|---|---|---|---|
| Regressão Logística | 0,234 | 0,386 | 0,168 | 0,644 | **0,423** |
| Gradient Boosting | 0,312 | 0,456 | 0,237 | 0,613 | 0,408 |
| Random Forest | 0,307 | 0,308 | 0,305 | 0,508 | 0,345 |
| Dummy (frequência da classe) | 0,465 | 0,303 | 1,000 | 0,500 | 0,303 |

### Campeão escolhido

A Regressão Logística foi escolhida, com `C = 0,1` e `class_weight="balanced"`. Ela tem o maior PR-AUC na validação (0,423), e o modelo linear é mais simples e interpretável que os demais. A vantagem sobre o Gradient Boosting (0,408) é pequena, e a escolha foi feita pelo critério definido acima, não por margem folgada.

O desempenho do campeão no teste, com limiar 0,5, foi:

| F1 | Precisão | Recall | ROC-AUC | PR-AUC |
|---|---|---|---|---|
| 0,301 | 0,438 | 0,230 | 0,629 | 0,338 |

### Como ler os resultados

- **PR-AUC.** Um modelo sem poder preditivo tem PR-AUC próximo da taxa de positivos. Na validação, o piso é 0,303 e o campeão chega a 0,423. No teste, o piso é 0,241 e o campeão chega a 0,338. O modelo fica acima do acaso nos dois blocos, com ganho moderado.
- **F1 com limiar 0,5 não compara modelos aqui.** O dummy, que prevê sempre "alterado", tem F1 de 0,465 na validação. Por isso a escolha usa PR-AUC, que não depende do limiar.
- **Mudança de distribuição.** A taxa de positivos cai de 51,8% no treino para 24,1% no teste. O modelo é treinado num período de maior atividade do que o período em que é avaliado.
- **Random Forest.** Com ROC-AUC de 0,508 na validação, ficou no nível do acaso, o que sugere sobreajuste ao período de treino.

### Limitações da etapa

- As amostras não são independentes, porque datas de referência consecutivas compartilham janelas. Por isso o split é por data e com purga.
- A base cobre poucos arquivos distintos, então o modelo pode aprender o comportamento de arquivos específicos e generalizar pouco.
- A taxa de positivos varia muito entre os blocos, o que limita a generalização para datas mais recentes.
- A busca de hiperparâmetros é enxuta, com poucas combinações por modelo, por limitação de prazo.

### Como executar

Execute a partir da pasta raiz `PMS_modulo1`, depois de rodar o Módulo 1:

```bash
python -m pip install -r requirements.txt
python src/pipeline_modelos/experimentos_4a.py
```

### Saídas

| Caminho | Conteúdo |
|---|---|
| `saida_4a/resultados_validacao.csv` | Comparação dos modelos na validação. |
| `saida_4a/champion.yaml` | Configuração do campeão (algoritmo, hiperparâmetros, desbalanceamento, limiar, colunas de entrada e métricas no teste). |
| `saida_4a/preprocessador.joblib` | Pré-processamento ajustado somente no treino. |

## Etapa 4B: treino final e binário

A 4B parte do `saida_4a/champion.yaml`, reproduz a divisão da 4A (1.953 amostras de treino, 432 de validação e 507 de teste), treina o campeão só com o bloco de treino e gera o binário usado pela API (Módulo 3). Ela também escolhe o limiar de decisão, o que é descrito abaixo.

### Como executar

```bash
python src/pipeline_modelos/experimentos_final_4b.py
```

### Escolha do limiar

O limiar de decisão é escolhido na validação, testando valores de 0,20 a 0,80 e selecionando o que maximiza o F1. Em caso de empate, fica o valor mais próximo de 0,5. O valor escolhido é 0,23. O teste é avaliado depois dessa escolha. As métricas com limiar 0,5 são mantidas para conferência com a 4A.

### Entradas e saídas

| Caminho | Conteúdo |
|---|---|
| `saida_4a/champion.yaml` | **Entrada.** Algoritmo, hiperparâmetros e colunas de entrada do campeão. |
| `saida_4b/pms_modelo.joblib` | **Saída.** Pipeline completo, lista de features, limiar escolhido e versão. |
| `saida_4b/metricas_teste_final.json` | Métricas no teste, com o limiar 0,5 e com o limiar escolhido. |
| `saida_4b/model_card.md` | Ficha do modelo: dados, contrato de entrada e saída, métricas e limitações. |

### Contrato para a API (Módulo 3)

Entrada: um registro com as 12 features abaixo, todas numéricas e não negativas. A coluna `arquivo` não é usada pelo modelo.

`qtd_alteracoes_obs`, `qtd_alteracoes_30d`, `linhas_adicionadas_obs`, `linhas_removidas_obs`, `churn_obs`, `qtd_autores_obs`, `dias_desde_ultima_alteracao`, `idade_dias`, `qtd_alteracoes_total_ate_T`, `complexidade`, `nloc`, `token_count`

Saída: probabilidade de alteração nos 90 dias seguintes e classe, usando o limiar gravado no binário.

Exemplo de uso:

```python
import joblib
import pandas as pd

pacote = joblib.load("saida_4b/pms_modelo.joblib")
modelo, features, limiar = pacote["pipeline"], pacote["features"], pacote["limiar"]

entrada = pd.DataFrame([{
    "qtd_alteracoes_obs": 13, "qtd_alteracoes_30d": 0,
    "linhas_adicionadas_obs": 61, "linhas_removidas_obs": 57,
    "churn_obs": 118, "qtd_autores_obs": 3,
    "dias_desde_ultima_alteracao": 82, "idade_dias": 180,
    "qtd_alteracoes_total_ate_T": 13, "complexidade": 0.0,
    "nloc": 2.0, "token_count": 8.0,
}])[features]

probabilidade = modelo.predict_proba(entrada)[:, 1][0]
classe = int(probabilidade >= limiar)
print(f"probabilidade={probabilidade:.3f} classe={classe}")
---
```

## Módulo 3: Serviço (API e Docker)

O Módulo 3 encapsula o binário `saida_4b/pms_modelo.joblib` em uma API REST com **FastAPI**, valida as entradas com **Pydantic** e empacota o serviço em **Docker**.

### Arquivos do módulo

* `src/servico/api.py`: inicializa a aplicação FastAPI, carrega o artefato `saida_4b/pms_modelo.joblib` (`pipeline`, `features` e `limiar = 0.23`), valida as entradas e expõe os endpoints `/health` e `/predict`.
* `tests/test_api.py`: testes automatizados da API (saúde, predição válida e rejeição HTTP `422` para valores negativos ou campos ausentes).
* `Dockerfile` e `.dockerignore`: configuração de build para execução isolada da API em contêiner.

### Pré-requisitos

* Python 3.11 ou superior (testado com Python 3.12).
* Dependências instaladas a partir de `requirements.txt`.
* O arquivo `saida_4b/pms_modelo.joblib` presente na pasta do projeto. Ele é gerado pela etapa 4B e já está incluído na entrega.

### Como rodar a API localmente

A API carrega o modelo por caminho relativo (`saida_4b/pms_modelo.joblib`). Por isso, os comandos devem ser executados a partir da pasta raiz `PMS_modulo1`.

Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn src.servico.api:app --host 0.0.0.0 --port 8000
```

Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn src.servico.api:app --host 0.0.0.0 --port 8000
```

Quando o servidor estiver pronto, o terminal mostra a linha `Application startup complete`. A API fica disponível em `http://localhost:8000`. Para encerrar o servidor, pressione `Ctrl+C`.

Com o servidor ativo, a documentação interativa (Swagger UI) fica em `http://localhost:8000/docs`, onde também é possível testar os endpoints pelo navegador.

### Endpoints

* `GET /health`: confirma que o serviço está online e que o modelo foi carregado. Informa o limiar configurado (`0.23`) e o total de features (`12`).
* `POST /predict`: recebe um JSON com as 12 features numéricas definidas no contrato da etapa 4B. O campo opcional `arquivo` é ignorado pelo modelo e apenas devolvido na resposta, para identificação.

Todos os campos numéricos exigem valores maiores ou iguais a zero. Se algum campo obrigatório faltar, tiver tipo inválido ou valor negativo, a API responde com HTTP `422 Unprocessable Entity`.

### Testando a API

Testes automatizados, a partir da pasta raiz e com o ambiente virtual ativado:

```bash
python -m pytest tests/ -v
```

Verificação rápida com a API no ar, em outro terminal (Linux/macOS):

```bash
curl http://localhost:8000/health
```

Predição com o exemplo do contrato (Linux/macOS):

```bash
curl -X POST http://localhost:8000/predict -H "Content-Type: application/json" -d '{"arquivo": "requests/sessions.py", "qtd_alteracoes_obs": 13, "qtd_alteracoes_30d": 0, "linhas_adicionadas_obs": 61, "linhas_removidas_obs": 57, "churn_obs": 118, "qtd_autores_obs": 3, "dias_desde_ultima_alteracao": 82, "idade_dias": 180, "qtd_alteracoes_total_ate_T": 13, "complexidade": 0.0, "nloc": 2.0, "token_count": 8.0}'
```

No Windows PowerShell, use `curl.exe` no lugar de `curl`, para evitar o alias do PowerShell.

Exemplo de requisição:

```json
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
  "token_count": 8.0
}
```

Exemplo de resposta (200 OK):

```json
{
  "arquivo": "requests/sessions.py",
  "probabilidade": 0.7466,
  "limiar_aplicado": 0.23,
  "alterou_proximo_periodo": 1,
  "classificacao": "Alteração prevista (90d)"
}
```

A probabilidade pode variar em outras entradas. A classe é `1` quando a probabilidade é maior ou igual ao limiar `0.23`.

### Como executar com Docker

A partir da pasta raiz do projeto, com o Docker instalado e em execução:

```bash
# 1. Construir a imagem
docker build -t pms-api:latest .

# 2. Iniciar o contêiner na porta 8000
docker run -d -p 8000:8000 --name pms-service pms-api:latest

# 3. Verificar se o serviço está no ar
curl http://localhost:8000/health
```

Para encerrar e remover o contêiner após a demonstração:

```bash
docker stop pms-service && docker rm pms-service
```
