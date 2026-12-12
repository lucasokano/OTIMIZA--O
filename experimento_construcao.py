"""Compara custos normais e tempos da construção para cinco valores de alpha."""

import csv
from pathlib import Path
import random
from statistics import mean, stdev
from time import perf_counter

from construcao import construir_arborescencia
from grafo import ler_grafo


def main():
    pasta_projeto = Path(__file__).resolve().parent
    pasta_resultados = pasta_projeto / "resultados"
    pasta_resultados.mkdir(exist_ok=True)
    caminho_individuais = pasta_resultados / "construcao_individuais.csv"
    caminho_consolidados = pasta_resultados / "construcao_consolidados.csv"
    valores_alpha = [0, 0.25, 0.5, 0.75, 1]
    sementes = range(30)

    with (
        caminho_individuais.open("w", encoding="utf-8", newline="") as arquivo_individuais,
        caminho_consolidados.open("w", encoding="utf-8", newline="") as arquivo_consolidados,
    ):
        individuais = csv.DictWriter(arquivo_individuais, fieldnames=[
            "instancia", "alpha", "semente", "custo_normal", "tempo_segundos",
        ])
        consolidados = csv.DictWriter(arquivo_consolidados, fieldnames=[
            "instancia", "alpha", "execucoes", "custo_minimo", "custo_maximo",
            "custo_medio", "desvio_padrao_amostral", "tempo_medio_segundos",
        ])
        individuais.writeheader()
        consolidados.writeheader()

        print("Custos sem prensas; desvio padrão amostral; tempo apenas da construção.")
        print(
            f"{'Instância':<10} {'Alpha':>5} {'Mínimo':>10} {'Máximo':>10} "
            f"{'Média':>12} {'Desvio padrão':>14} {'Tempo médio (s)':>16}",
            flush=True,
        )

        for numero in range(1, 13):
            nome_instancia = f"ioad{numero:02d}"
            # A leitura acontece uma única vez, fora das execuções de construção.
            grafo = ler_grafo(pasta_projeto / "ioad" / f"{nome_instancia}.dat")

            for alpha in valores_alpha:
                custos = []
                tempos = []
                for semente in sementes:
                    # A construção existente usa o gerador global do módulo random.
                    random.seed(semente)
                    inicio = perf_counter()
                    arborescencia = construir_arborescencia(grafo, alpha)
                    tempo_construcao = perf_counter() - inicio

                    custo_normal = sum(
                        grafo["arcos"][identificador]["custo_normal"]
                        for identificador in arborescencia["pred"]
                        if identificador is not None
                    )
                    custos.append(custo_normal)
                    tempos.append(tempo_construcao)
                    individuais.writerow({
                        "instancia": nome_instancia, "alpha": alpha,
                        "semente": semente, "custo_normal": custo_normal,
                        "tempo_segundos": tempo_construcao,
                    })

                resumo = {
                    "instancia": nome_instancia, "alpha": alpha,
                    "execucoes": len(custos), "custo_minimo": min(custos),
                    "custo_maximo": max(custos), "custo_medio": mean(custos),
                    "desvio_padrao_amostral": stdev(custos),
                    "tempo_medio_segundos": mean(tempos),
                }
                consolidados.writerow(resumo)
                print(
                    f"{nome_instancia:<10} {alpha:>5.2f} {resumo['custo_minimo']:>10} "
                    f"{resumo['custo_maximo']:>10} {resumo['custo_medio']:>12.2f} "
                    f"{resumo['desvio_padrao_amostral']:>14.2f} "
                    f"{resumo['tempo_medio_segundos']:>16.6f}",
                    flush=True,
                )

    print(f"\nResultados individuais: {caminho_individuais}")
    print(f"Resultados consolidados: {caminho_consolidados}")
    print("Uma nova execução substitui esses dois arquivos CSV.")


if __name__ == "__main__":
    main()
