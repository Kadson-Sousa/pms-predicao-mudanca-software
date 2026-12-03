"""Análise exploratória: gera reports/eda_resumo.md e gráficos em reports/figuras/."""
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import pandas as pd


# Identidade visual dos gráficos: cores suaves, bom contraste e leitura limpa.
CORES = {
    "principal": "#8E6C9F",   # lilás
    "secundaria": "#C98291",  # rosa queimado
    "apoio": "#83A9C2",       # azul suave
    "destaque": "#D99B65",    # terracota
    "texto": "#34313A",
    "grade": "#EAE5ED",
    "positivo": "#83A9C2",
    "negativo": "#C98291",
}


def _configurar_grafico(ax, titulo, ylabel=None):
    """Padroniza a aparência sem alterar os dados exibidos."""
    ax.set_title(titulo, loc="left", fontsize=13, fontweight="bold",
                 color=CORES["texto"], pad=20)
    if ylabel:
        ax.set_ylabel(ylabel, color=CORES["texto"], labelpad=8)
    ax.set_xlabel(ax.get_xlabel(), color=CORES["texto"])
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=CORES["grade"], linewidth=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(CORES["grade"])
    ax.spines["bottom"].set_color(CORES["grade"])
    ax.tick_params(axis="both", colors=CORES["texto"], labelsize=9)

from config import (
    CAMINHO_BASE,
    CAMINHO_EVENTOS_LIMPOS,
    CAMINHO_METADADOS,
    NOME_ROTULO,
    PASTA_RELATORIOS,
    ROTULO_DIAS,
)


def _salvar(fig, nome):
    pasta = PASTA_RELATORIOS / "figuras"
    pasta.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(pad=2.0)
    fig.savefig(pasta / nome, dpi=220, bbox_inches="tight",
                facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------ formatação pt-BR
def _br(x, casas=0):
    """1234.5 -> '1.234,5' (separadores no padrão brasileiro)."""
    s = f"{x:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(x, casas=1):
    return f"{x * 100:.{casas}f}%".replace(".", ",")


def _data_br(ts):
    return pd.Timestamp(ts).strftime("%d/%m/%Y")


def _tabela(cabecalho, linhas, alinhamento):
    """Monta tabela Markdown. alinhamento: string com 'e' (esquerda) ou 'd' (direita) por coluna."""
    sep = "|".join("---:" if a == "d" else "---" for a in alinhamento)
    saida = ["| " + " | ".join(cabecalho) + " |", f"|{sep}|"]
    for linha in linhas:
        saida.append("| " + " | ".join(str(c) for c in linha) + " |")
    return saida


def gerar_relatorio(rotulo_dias=ROTULO_DIAS):
    base = pd.read_csv(CAMINHO_BASE, parse_dates=["data_referencia"])
    ev = pd.read_csv(CAMINHO_EVENTOS_LIMPOS, parse_dates=["data"])
    ev["data"] = pd.to_datetime(ev["data"], utc=True)
    reais = ev[ev["alteracao_real"]]

    # 1) alterações por trimestre
    por_tri = reais.groupby(
        reais["data"].dt.tz_localize(None).dt.to_period("Q")
    ).size()

    fig, ax = plt.subplots(figsize=(12, 4.8))

    posicoes = range(len(por_tri))

    ax.bar(
        posicoes,
        por_tri.values,
        color=CORES["principal"],
        width=0.58,
        edgecolor="white",
        linewidth=0.45,
        zorder=3
    )

    _configurar_grafico(
        ax,
        "Alterações de arquivos por trimestre",
        "Número de alterações"
    )

    # Exibe somente um rótulo por ano
    anos = [periodo.year for periodo in por_tri.index]

    posicoes_ano = [
        i for i, ano in enumerate(anos)
        if i == 0 or ano != anos[i - 1]
    ]

    ax.set_xticks(posicoes_ano)

    ax.set_xticklabels(
        [str(anos[i]) for i in posicoes_ano],
        rotation=0,
        ha="center"
    )

    ax.set_xlabel("Ano")

    ax.grid(axis="x", visible=False)
    ax.grid(
        axis="y",
        color=CORES["grade"],
        linewidth=0.8,
        zorder=0
    )

    ax.margins(x=0.015)

    _salvar(fig, "01_alteracoes_por_trimestre.png")

    # 2) taxa do rótulo ao longo do tempo
    por_ano = base.groupby(base["data_referencia"].dt.year)[NOME_ROTULO].agg(["mean", "size"])
    fig, ax = plt.subplots(figsize=(9, 4.8))
    barras = ax.bar(
        por_ano.index.astype(str), por_ano["mean"],
        color=CORES["apoio"], width=0.62, edgecolor="white", linewidth=0.8
    )
    _configurar_grafico(
        ax, "Proporção de arquivos alterados nos 90 dias seguintes",
        "Proporção de positivos"
    )
    ax.set_ylim(0, 1.12)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1))
    ax.grid(axis="x", visible=False)
    for barra, valor in zip(barras, por_ano["mean"]):
        ax.annotate(
            f"{valor:.1%}".replace(".", ","),
            (barra.get_x() + barra.get_width() / 2, barra.get_height()),
            xytext=(0, 6), textcoords="offset points",
            ha="center", va="bottom", fontsize=9,
            fontweight="bold", color=CORES["texto"]
        )
    _salvar(fig, "02_taxa_rotulo_por_ano.png")

    # 3) arquivos mais alterados
    top = reais["arquivo"].value_counts().head(15)[::-1]
    fig, ax = plt.subplots(figsize=(10, 7))
    barras = ax.barh(
        top.index, top.values,
        color=CORES["secundaria"], height=0.68,
        edgecolor="white", linewidth=0.7
    )
    _configurar_grafico(ax, "15 arquivos com maior número de alterações")
    ax.set_xlabel("Número de alterações")
    ax.grid(axis="x", color=CORES["grade"], linewidth=0.8)
    ax.grid(axis="y", visible=False)
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="y", labelsize=8)
    limite = max(top.values) if len(top) else 0
    ax.set_xlim(0, limite * 1.13 if limite else 1)
    for barra, valor in zip(barras, top.values):
        ax.annotate(
            f"{int(valor)}",
            (barra.get_width(), barra.get_y() + barra.get_height() / 2),
            xytext=(5, 0), textcoords="offset points",
            ha="left", va="center", fontsize=8,
            color=CORES["texto"], fontweight="bold"
        )
    _salvar(fig, "03_top_arquivos.png")

    # 4) correlação das features com o rótulo
    from limpeza import FEATURES, dividir_temporal
    corr = base[FEATURES + [NOME_ROTULO]].corr()[NOME_ROTULO].drop(NOME_ROTULO).sort_values()
    treino, teste = dividir_temporal(base, rotulo_dias=rotulo_dias)
    resumo_split = pd.DataFrame([
        {"particao": "treino", "amostras": len(treino),
         "positivos": int(treino[NOME_ROTULO].sum()),
         "taxa_positivos": treino[NOME_ROTULO].mean(),
         "data_inicial": treino["data_referencia"].min().date(),
         "data_final": treino["data_referencia"].max().date()},
        {"particao": "teste", "amostras": len(teste),
         "positivos": int(teste[NOME_ROTULO].sum()),
         "taxa_positivos": teste[NOME_ROTULO].mean(),
         "data_inicial": teste["data_referencia"].min().date(),
         "data_final": teste["data_referencia"].max().date()},
    ])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    cores_corr = [
        CORES["negativo"] if valor < 0 else CORES["positivo"]
        for valor in corr.values
    ]
    barras = ax.barh(
        corr.index, corr.values, color=cores_corr,
        height=0.68, edgecolor="white", linewidth=0.7
    )
    _configurar_grafico(
        ax, "Correlação de Pearson entre as variáveis e o rótulo"
    )
    ax.set_xlabel("Coeficiente de correlação")
    ax.axvline(0, color=CORES["texto"], linewidth=0.9, alpha=0.7)
    ax.grid(axis="x", color=CORES["grade"], linewidth=0.8)
    ax.grid(axis="y", visible=False)
    maior = max(abs(corr.min()), abs(corr.max())) if len(corr) else 1
    ax.set_xlim(-maior * 1.25, maior * 1.25)
    for barra, valor in zip(barras, corr.values):
        deslocamento = 5 if valor >= 0 else -5
        ax.annotate(
            f"{valor:+.2f}".replace(".", ","),
            (valor, barra.get_y() + barra.get_height() / 2),
            xytext=(deslocamento, 0), textcoords="offset points",
            ha="left" if valor >= 0 else "right", va="center",
            fontsize=8, fontweight="bold", color=CORES["texto"]
        )
    _salvar(fig, "04_correlacao_rotulo.png")

    # ------------------------------------------------------------------ relatório
    meta = json.loads(CAMINHO_METADADOS.read_text(encoding="utf-8")) if CAMINHO_METADADOS.exists() else {}
    ultimo_commit = meta.get("ultimo_commit")
    fim_historico = ev["data"].max()

    # --- números calculados a partir dos dados (não escritos à mão)
    desc = base[FEATURES].describe().T
    contagem = reais["arquivo"].value_counts()
    top3 = contagem.head(3)
    part_top3 = top3.sum() / len(reais)
    part_top15 = contagem.head(15).sum() / len(reais)
    nomes_top3 = [a.split("/")[-1] for a in top3.index]
    tri_pico, tri_pico_val = por_tri.idxmax(), int(por_tri.max())
    tri_final, tri_final_val = por_tri.index[-1], int(por_tri.iloc[-1])
    ano_ini, ano_fim = por_ano.index[0], por_ano.index[-1]
    ano_min = por_ano["mean"].idxmin()
    taxa_tr = treino[NOME_ROTULO].mean()
    taxa_te = teste[NOME_ROTULO].mean()
    purgadas = len(base) - len(treino) - len(teste)
    corr_max, corr_min = corr.idxmax(), corr.idxmin()

    linhas = [
        "# Análise exploratória — PMS (`requests`)",
        "",
        "> Predição de Mudança de Software · CK0444 · UFC 2026.2",
        "",
        "## 1. Visão geral da base",
        "",
        *_tabela(
            ["Item", "Valor"],
            [
                ["Período do histórico no recorte", f"{_data_br(ev['data'].min())} a {_data_br(fim_historico)}"],
                ["Último commit do repositório", _data_br(ultimo_commit) if ultimo_commit else "n/d"],
                ["Eventos limpos", f"{_br(len(ev))} ({_br(len(reais))} alterações reais)"],
                ["Arquivos distintos nos eventos", _br(ev["arquivo"].nunique())],
                ["Amostras na base (arquivo × data `T`)", f"**{_br(len(base))}**"],
                ["Arquivos com ao menos uma amostra válida", f"**{_br(base['arquivo'].nunique())}**"],
                ["Proporção de positivos", f"**{_pct(base[NOME_ROTULO].mean())}**"],
            ],
            "ed",
        ),
        "",
        "Cada linha da base é um par (arquivo, data de referência `T`). As variáveis descrevem "
        "o passado do arquivo e o rótulo diz se ele foi alterado nos 90 dias seguintes. "
        "A proporção geral de positivos mostra classes razoavelmente equilibradas, mas, como "
        "as seções seguintes mostram, essa média esconde uma variação grande ao longo do tempo.",
    ]

    if ultimo_commit and pd.Timestamp(ultimo_commit).tz_convert("UTC") > fim_historico + pd.Timedelta(days=1):
        linhas += [
            "",
            f"> **Nota sobre as datas:** o histórico de alterações termina em {_data_br(fim_historico)}, "
            f"mas o último commit do repositório é de {_data_br(ultimo_commit)}. Os commits finais não "
            "alteraram arquivos `.py` do pacote `requests/`, por isso não geram eventos. A última data de "
            "referência respeita o limite `último commit − 90 dias`.",
        ]

    linhas += [
        "",
        "---",
        "",
        "## 2. Perfil das variáveis",
        "",
        *_tabela(
            ["Variável", "Média", "Mediana", "75%", "Máximo"],
            [
                [f"`{nome}`", _br(r["mean"], 2), _br(r["50%"], 1), _br(r["75%"], 1), _br(r["max"], 0)]
                for nome, r in desc.iterrows()
            ],
            "edddd",
        ),
        "",
        "**O que isso diz:**",
        "",
        "- **Distribuições assimétricas.** Em quase todas as variáveis de atividade a média fica acima "
        "da mediana: poucas amostras concentram valores extremos.",
        f"- **O \"silêncio recente\" é comum.** Em `qtd_alteracoes_30d`, o percentil 75 é "
        f"{_br(desc.loc['qtd_alteracoes_30d', '75%'], 0)}, ou seja, a maior parte das amostras não teve "
        "alteração nos 30 dias anteriores a `T`.",
        "- **Arquivos pequenos e grandes convivem.** `complexidade`, `nloc` e `token_count` têm mediana "
        "bem abaixo da média, o que indica uma mistura de arquivos curtos e simples com arquivos grandes e complexos.",
        f"- **Arquivos antigos.** A idade mediana é de cerca de {_br(desc.loc['idade_dias', '50%'] / 365.25, 1)} anos.",
        "- **Escalas muito diferentes.** As variáveis vão de 0 a milhares, então modelos sensíveis à "
        "escala precisarão de normalização.",
        "",
        "---",
        "",
        "## 3. Atividade do projeto ao longo do tempo",
        "",
        "![Alterações por trimestre](figuras/01_alteracoes_por_trimestre.png)",
        "",
        "**Leitura:**",
        "",
        f"- O maior volume foi em **{tri_pico}**, com {_br(tri_pico_val)} alterações em um único trimestre.",
        f"- No trimestre mais recente da série ({tri_final}) foram {_br(tri_final_val)} alterações.",
        "- O gráfico mostra a mudança de fase do projeto: de desenvolvimento acelerado nos primeiros anos "
        "para um regime de manutenção mais esparsa, com possíveis retomadas.",
        "- O eixo mostra apenas trimestres com pelo menos uma alteração, então períodos parados "
        "aparecem mais curtos do que realmente foram.",
        "",
        "Essa mudança de ritmo torna a tarefa de prever alterações mais ou menos difícil conforme a época.",
        "",
        "---",
        "",
        "## 4. Como o rótulo muda no tempo",
        "",
        "![Taxa de positivos por ano](figuras/02_taxa_rotulo_por_ano.png)",
        "",
        *_tabela(
            ["Ano de `T`", "% positivos", "Amostras"],
            [[ano, _pct(r["mean"]), _br(r["size"])] for ano, r in por_ano.iterrows()],
            "edd",
        ),
        "",
        "**Leitura:**",
        "",
        f"- A proporção de arquivos alterados nos 90 dias seguintes vai de {_pct(por_ano.loc[ano_ini, 'mean'], 0)} "
        f"em {ano_ini} até um mínimo de {_pct(por_ano.loc[ano_min, 'mean'], 0)} em {ano_min}, "
        f"e chega a {_pct(por_ano.loc[ano_fim, 'mean'], 0)} em {ano_fim}. Acompanha a história do gráfico anterior.",
        f"- Os anos das pontas têm menos amostras ({ano_ini}: {_br(por_ano.loc[ano_ini, 'size'])}; "
        f"{ano_fim}: {_br(por_ano.loc[ano_fim, 'size'])}), então pesam menos na leitura.",
        "",
        "### Diagnóstico do split temporal",
        "",
        *_tabela(
            ["Partição", "Amostras", "Positivos", "Taxa de positivos", "Período das datas `T`"],
            [
                [
                    r["particao"].capitalize(),
                    _br(r["amostras"]),
                    _br(r["positivos"]),
                    f"**{_pct(r['taxa_positivos'])}**",
                    f"{_data_br(r['data_inicial'])} a {_data_br(r['data_final'])}",
                ]
                for _, r in resumo_split.iterrows()
            ],
            "edddd",
        ),
        "",
        f"({_br(purgadas)} amostras ficaram de fora pela purga de {rotulo_dias} dias entre treino e teste.)",
        "",
        f"**Leitura:** a taxa de positivos vai de {_pct(taxa_tr)} no treino a {_pct(taxa_te)} no teste "
        f"(diferença de {_br(abs(taxa_tr - taxa_te) * 100, 1)} pontos percentuais). Treino e teste vêm de "
        "fases diferentes do projeto, o que sugere uma possível **mudança de comportamento ao longo do "
        "tempo (*concept drift*)** ou efeito da composição das amostras. ",
        "",
        "---",
        "",
        "## 5. Quais arquivos mudam mais",
        "",
        "![Arquivos mais alterados](figuras/03_top_arquivos.png)",
        "",
        "**Leitura:**",
        "",
        f"- As alterações são **concentradas**: `{nomes_top3[0]}`, `{nomes_top3[1]}` e `{nomes_top3[2]}` "
        f"somam {_pct(part_top3, 0)} das {_br(len(reais))} alterações reais "
        f"({_br(top3.iloc[0])}, {_br(top3.iloc[1])} e {_br(top3.iloc[2])}, respectivamente).",
        f"- Os 15 arquivos do gráfico respondem por {_pct(part_top15, 0)} do total.",
        "- Os arquivos mais alterados tendem a ser também os maiores, o que ajuda a explicar a "
        "associação entre tamanho e mudança vista na próxima seção.",
        "",
        " Este gráfico descreve o **histórico**. Ele não garante que esses arquivos continuarão "
        "sendo os mais alterados no futuro.",
        "",
        "---",
        "",
        "## 6. Quais variáveis se associam ao rótulo",
        "",
        "![Correlação com o rótulo](figuras/04_correlacao_rotulo.png)",
        "",
        *_tabela(
            ["Variável", "Correlação de Pearson"],
            [[f"`{nome}`", f"{valor:+.2f}".replace(".", ",")] for nome, valor in corr.sort_values(ascending=False).items()],
            "ed",
        ),
        "",
        "**Leitura:**",
        "",
        f"- A associação positiva mais forte é de `{corr_max}` ({corr[corr_max]:+.2f}), e a negativa mais forte "
        f"é de `{corr_min}` ({corr[corr_min]:+.2f}).".replace(".", ","),
        "- Nenhuma variável tem correlação forte isoladamente. Os sinais existem, mas são modestos.",
        "- Variáveis de **atividade recente** (autores, alterações, linhas) e de **tamanho/complexidade** "
        "tendem a se associar positivamente com a chance de nova alteração: arquivos \"vivos\" e maiores mudam mais.",
        "- Variáveis de **tempo** (tempo desde a última alteração e idade do arquivo) se associam "
        "negativamente: quanto mais parado e mais antigo, menor a chance de mudar. No caso de `idade_dias`, "
        "parte disso pode refletir o efeito do calendário visto na seção 4, já que arquivos \"mais velhos\" "
        "aparecem em datas em que o projeto estava mais calmo.",
        "",
        "**Cuidados de leitura:**",
        "",
        "1. A correlação de Pearson mede só relação **linear**, uma variável por vez, e não prova causalidade.",
        "2. As variáveis de atividade (alterações, linhas, churn) são parecidas entre si e carregam informação repetida.",
        "3. Como os dados são muito assimétricos, outliers podem influenciar o valor da correlação.",
        "4. A correlação foi calculada sobre a base inteira, incluindo o período do teste. Ela serve para "
        "descrever os dados, não para escolher features.",
        "",
        "---",
        "",
        "*Figuras em `reports/figuras/`.*",
    ]

    PASTA_RELATORIOS.mkdir(parents=True, exist_ok=True)
    (PASTA_RELATORIOS / "eda_resumo.md").write_text("\n".join(linhas), encoding="utf-8")
    print(f"Relatório salvo em: {PASTA_RELATORIOS / 'eda_resumo.md'}")


if __name__ == "__main__":
    gerar_relatorio()