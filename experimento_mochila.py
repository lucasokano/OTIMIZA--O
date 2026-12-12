"""Avalia a construção seguida da instalação ótima das prensas, sem busca local."""

import csv
from pathlib import Path
import random
from statistics import mean, stdev
from time import perf_counter

from construcao import construir_arborescencia
from grafo import ler_grafo
from mochila import instalar_prensas


def main():
    pasta_projeto = Path(__file__).resolve().parent
    pasta_resultados = pasta_projeto / "resultados"
    pasta_resultados.mkdir(exist_ok=True)
    caminho_individuais = pasta_resultados / "mochila_individuais.csv"
    caminho_consolidados = pasta_resultados / "mochila_consolidados.csv"
    valores_alpha = [0, 0.25, 0.5, 0.75, 1]
    sementes = range(30)
    metricas = [
        "custo_inicial", "custo_final", "economia_absoluta", "economia_percentual",
        "prensas_instaladas", "orcamento_utilizado", "tempo_construcao_segundos",
        "tempo_mochila_segundos",
    ]
    campos_individuais = ["instancia", "alpha", "semente", "orcamento_disponivel"] + metricas
    campos_consolidados = ["instancia", "alpha", "execucoes", "orcamento_disponivel"]
    for metrica in metricas:
        for estatistica in ("minimo", "maximo", "medio", "desvio_padrao_amostral"):
            campos_consolidados.append(f"{metrica}_{estatistica}")

    with (
        caminho_individuais.open("w", encoding="utf-8", newline="") as arquivo_individuais,
        caminho_consolidados.open("w", encoding="utf-8", newline="") as arquivo_consolidados,
    ):
        individuais = csv.DictWriter(arquivo_individuais, fieldnames=campos_individuais)
        consolidados = csv.DictWriter(arquivo_consolidados, fieldnames=campos_consolidados)
        individuais.writeheader()
        consolidados.writeheader()
        print("Custos após as prensas; desvio padrão amostral; tempos em segundos.")
        print(
            f"{'Instância':<10} {'Alpha':>5} {'Mínimo':>10} {'Máximo':>10} "
            f"{'Média':>12} {'Desvio':>12} {'Mochila (s)':>13}", flush=True,
        )

        for numero in range(1, 13):
            nome_instancia = f"ioad{numero:02d}"
            grafo = ler_grafo(pasta_projeto / "ioad" / f"{nome_instancia}.dat")
            for alpha in valores_alpha:
                registros = []
                for semente in sementes:
                    random.seed(semente)
                    inicio = perf_counter()
                    arborescencia_inicial = construir_arborescencia(grafo, alpha)
                    tempo_construcao = perf_counter() - inicio

                    inicio = perf_counter()
                    arborescencia_com_prensas = instalar_prensas(grafo, arborescencia_inicial)
                    tempo_mochila = perf_counter() - inicio

                    custo_inicial = 0
                    custo_final = 0
                    orcamento_utilizado = 0
                    for escritorio in range(1, grafo["n"] + 1):
                        if escritorio == grafo["raiz"]:
                            continue
                        identificador = arborescencia_com_prensas["pred"][escritorio]
                        arco = grafo["arcos"][identificador]
                        custo_inicial += arco["custo_normal"]
                        if arborescencia_com_prensas["prensa"][escritorio]:
                            custo_final += arco["custo_prensa"]
                            orcamento_utilizado += arco["custo_instalacao"]
                        else:
                            custo_final += arco["custo_normal"]
                    economia = custo_inicial - custo_final
                    registro = {
                        "instancia": nome_instancia, "alpha": alpha, "semente": semente,
                        "orcamento_disponivel": grafo["orcamento"],
                        "custo_inicial": custo_inicial, "custo_final": custo_final,
                        "economia_absoluta": economia,
                        "economia_percentual": 100 * economia / custo_inicial if custo_inicial != 0 else None,
                        "prensas_instaladas": sum(arborescencia_com_prensas["prensa"]),
                        "orcamento_utilizado": orcamento_utilizado,
                        "tempo_construcao_segundos": tempo_construcao,
                        "tempo_mochila_segundos": tempo_mochila,
                    }
                    registros.append(registro)
                    individuais.writerow(registro)
                    arquivo_individuais.flush()

                resumo = {
                    "instancia": nome_instancia, "alpha": alpha, "execucoes": len(registros),
                    "orcamento_disponivel": grafo["orcamento"],
                }
                for metrica in metricas:
                    valores = [r[metrica] for r in registros if r[metrica] is not None]
                    resumo[f"{metrica}_minimo"] = min(valores) if valores else None
                    resumo[f"{metrica}_maximo"] = max(valores) if valores else None
                    resumo[f"{metrica}_medio"] = mean(valores) if valores else None
                    resumo[f"{metrica}_desvio_padrao_amostral"] = (
                        stdev(valores) if len(valores) > 1 else (0 if valores else None)
                    )
                consolidados.writerow(resumo)
                arquivo_consolidados.flush()
                print(
                    f"{nome_instancia:<10} {alpha:>5.2f} {resumo['custo_final_minimo']:>10} "
                    f"{resumo['custo_final_maximo']:>10} {resumo['custo_final_medio']:>12.2f} "
                    f"{resumo['custo_final_desvio_padrao_amostral']:>12.2f} "
                    f"{resumo['tempo_mochila_segundos_medio']:>13.6f}", flush=True,
                )

    print(f"\nResultados individuais: {caminho_individuais}")
    print(f"Resultados consolidados: {caminho_consolidados}")
    print("Uma nova execução substitui apenas os dois CSVs deste experimento.")


if __name__ == "__main__":
    main()
