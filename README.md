# PMS — Predição de Mudança de Software
## Módulo 1: Pipeline de Dados

Trabalho final de Engenharia de Sistemas Inteligentes (CK0444, UFC, 2026.2).

**Problema:** para cada arquivo Python do pacote `requests` do repositório
[`psf/requests`](https://github.com/psf/requests), em uma data de referência `T`,
prever se o arquivo sofrerá uma alteração real nos 90 dias seguintes. As variáveis
explicativas são calculadas usando somente informações disponíveis antes de `T`.

## 1. Como executar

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

Para o Módulo 2, `dividir_temporal` separa as amostras cronologicamente:

- Treino: datas anteriores ao corte, com purga de 90 dias.
- Teste: datas a partir do corte.
- A purga garante que a janela futura usada para rotular a última amostra de treino não avance sobre o início do período de teste.

Na execução final, a base continha 3.000 amostras. Após a separação temporal, foram utilizadas 2.295 amostras para treino e 669 para teste. Outras 36 amostras foram excluídas pela purga temporal de 90 dias, correspondendo às datas de referência 10/06/2023 e 10/07/2023.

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
