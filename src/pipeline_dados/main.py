"""Executa o Módulo 1 (pipeline de dados) do PMS.

Uso (a partir da raiz do projeto):
    python src/pipeline_dados/main.py
    python src/pipeline_dados/main.py --pular-extracao        # reaproveita o CSV bruto
    python src/pipeline_dados/main.py --obs-dias 365 --rotulo-dias 180 --passo-dias 30
"""
import argparse

from config import NOME_ROTULO, OBS_DIAS, PASSO_DIAS, ROTULO_DIAS


def main():
    parser = argparse.ArgumentParser(description="Pipeline de dados - PMS")
    parser.add_argument("--pular-extracao", action="store_true",
                        help="não reextrai do Git; usa data/raw/eventos_brutos_requests.csv")
    parser.add_argument("--obs-dias", type=int, default=OBS_DIAS)
    parser.add_argument("--rotulo-dias", type=int, default=ROTULO_DIAS)
    parser.add_argument("--passo-dias", type=int, default=PASSO_DIAS)
    parser.add_argument("--sem-eda", action="store_true", help="não gera relatório/gráficos")
    parser.add_argument(
        "--commit", type=str, default=None,
        help="hash do commit do repositório psf/requests a usar (reprodutibilidade)",
    )
    args = parser.parse_args()

    print("INICIANDO PIPELINE DE DADOS")

    if not args.pular_extracao:
        from extracao import executar_extracao  # exige PyDriller
        print("\nETAPA 1 - EXTRAÇÃO")
        executar_extracao(commit=args.commit)

    from limpeza import dividir_temporal, executar_limpeza
    print("\nETAPA 2 - LIMPEZA, TRATAMENTO E CONSTRUÇÃO DA BASE")
    base, resumo = executar_limpeza(args.obs_dias, args.rotulo_dias, args.passo_dias)

    auditoria = resumo.get("auditoria_arquivos", {})
    descartes = resumo.get("descartes", {})
    print("\nAUDITORIA DO RECORTE")
    print(f"  arquivos com eventos: {auditoria.get('arquivos_com_eventos', 'n/d')}")
    print(f"  arquivos com amostras válidas: {auditoria.get('arquivos_com_amostras_validas', 'n/d')}")
    print(f"  amostras descartadas por remoção: {descartes.get('removidos_na_janela_do_rotulo', 'n/d')}")
    print(f"  amostras descartadas por métricas ausentes: {descartes.get('sem_metricas', 'n/d')}")
    print(f"  detalhes por arquivo: {resumo.get('auditoria_arquivos') and 'data/processed/resumo_base.json'}")

    print("\nSPLIT TEMPORAL (exemplo para o Módulo 2)")
    treino, teste = dividir_temporal(base, rotulo_dias=args.rotulo_dias)
    for nome, parte in (("treino", treino), ("teste", teste)):
        print(f"  {nome}: {len(parte)} linhas | "
              f"{parte[NOME_ROTULO].mean():.1%} positivos | "
              f"{parte['data_referencia'].min().date()} a {parte['data_referencia'].max().date()}")

    if not args.sem_eda:
        from eda import gerar_relatorio
        print("\nETAPA 3 - ANÁLISE EXPLORATÓRIA")
        gerar_relatorio(rotulo_dias=args.rotulo_dias)

    print("\nPIPELINE CONCLUÍDO!")
    print(f"Base: {resumo['amostras']} linhas, {resumo['arquivos']} arquivos, "
          f"{resumo['taxa_positivos']:.1%} positivos")


if __name__ == "__main__":
    main()
