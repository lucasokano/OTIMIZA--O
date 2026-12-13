"""Mede a vizinhança e estima uma varredura na árvore fixa, sem executar mochila.

Estimativa = tempo medido da vizinhança + número de trocas válidas multiplicado
pelo tempo médio anterior da mochila para a mesma instância e alpha.
Não inclui reinícios por melhorias nem mede a futura avaliação das candidatas.
"""

import csv
from math import isfinite
from pathlib import Path
import random
from statistics import mean, stdev
from time import perf_counter

from construcao import construir_arborescencia
from grafo import ler_grafo
from vizinhanca import gerar_vizinhanca


def ler_tempos_mochila(caminho):
    tempos = {}
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        for registro in csv.DictReader(arquivo):
            chave = (registro["instancia"], float(registro["alpha"]))
            tempo = float(registro["tempo_mochila_segundos_medio"])
            if chave in tempos:
                raise ValueError(f"Tempo da mochila duplicado para {chave}.")
            if not isfinite(tempo) or tempo < 0:
                raise ValueError(f"Tempo da mochila inválido para {chave}.")
            tempos[chave] = tempo
    return tempos


def main():
    pasta_projeto = Path(__file__).resolve().parent
    pasta_resultados = pasta_projeto / "resultados"
    caminho_tempos = pasta_resultados / "mochila_consolidados.csv"
    tempos_mochila = ler_tempos_mochila(caminho_tempos)
    valores_alpha = [0, 0.25, 0.5, 0.75, 1]
    sementes = range(30)
    for numero in range(1, 13):
        for alpha in valores_alpha:
            if (f"ioad{numero:02d}", alpha) not in tempos_mochila:
                raise ValueError(f"Falta o tempo anterior da mochila para ioad{numero:02d}, alpha {alpha}.")

    caminho_individuais = pasta_resultados / "vizinhanca_individuais.csv"
    caminho_consolidados = pasta_resultados / "vizinhanca_consolidados.csv"
    metricas = [
        "trocas_candidatas", "trocas_validas", "trocas_invalidas",
        "percentual_trocas_validas", "tempo_vizinhanca_medido_segundos",
        "tempo_varredura_estimado_segundos",
    ]
    campos_referencia = ["tempo_mochila_referencia_segundos", "fonte_tempo_mochila"]
    campos_individuais = ["instancia", "alpha", "semente"] + campos_referencia + metricas
    campos_consolidados = ["instancia", "alpha", "execucoes"] + campos_referencia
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
        print("Medido: geração e verificação dos ciclos. Nenhuma mochila será executada.")
        print("Estimado: tempo medido + trocas válidas × média anterior da mochila.")
        print("A estimativa considera uma varredura na árvore fixa, sem reinícios nem cópias de candidatas.")
        print(
            f"{'Instância':<10} {'Alpha':>5} {'Candidatas':>12} {'Válidas':>12} "
            f"{'Inválidas':>12} {'Válidas (%)':>12} {'Medido (s)':>12} {'Estimado (s)':>14}",
            flush=True,
        )

        for numero in range(1, 13):
            nome_instancia = f"ioad{numero:02d}"
            grafo = ler_grafo(pasta_projeto / "ioad" / f"{nome_instancia}.dat")
            for alpha in valores_alpha:
                registros = []
                tempo_mochila = tempos_mochila[(nome_instancia, alpha)]
                for semente in sementes:
                    random.seed(semente)
                    arborescencia = construir_arborescencia(grafo, alpha)

                    inicio = perf_counter()
                    vizinhanca = gerar_vizinhanca(grafo, arborescencia)
                    tempo_vizinhanca = perf_counter() - inicio

                    candidatas = vizinhanca["trocas_candidatas"]
                    validas = len(vizinhanca["trocas_validas"])
                    registro = {
                        "instancia": nome_instancia, "alpha": alpha, "semente": semente,
                        "tempo_mochila_referencia_segundos": tempo_mochila,
                        "fonte_tempo_mochila": caminho_tempos.name,
                        "trocas_candidatas": candidatas, "trocas_validas": validas,
                        "trocas_invalidas": vizinhanca["trocas_invalidas"],
                        "percentual_trocas_validas": 100 * validas / candidatas if candidatas else None,
                        "tempo_vizinhanca_medido_segundos": tempo_vizinhanca,
                        "tempo_varredura_estimado_segundos": tempo_vizinhanca + validas * tempo_mochila,
                    }
                    registros.append(registro)
                    individuais.writerow(registro)
                resumo = {
                    "instancia": nome_instancia, "alpha": alpha, "execucoes": len(registros),
                    "tempo_mochila_referencia_segundos": tempo_mochila,
                    "fonte_tempo_mochila": caminho_tempos.name,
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
                arquivo_individuais.flush()
                arquivo_consolidados.flush()
                percentual = resumo["percentual_trocas_validas_medio"]
                texto_percentual = f"{percentual:.2f}" if percentual is not None else "indefinido"
                print(
                    f"{nome_instancia:<10} {alpha:>5.2f} {resumo['trocas_candidatas_medio']:>12.2f} "
                    f"{resumo['trocas_validas_medio']:>12.2f} {resumo['trocas_invalidas_medio']:>12.2f} "
                    f"{texto_percentual:>12} {resumo['tempo_vizinhanca_medido_segundos_medio']:>12.6f} "
                    f"{resumo['tempo_varredura_estimado_segundos_medio']:>14.2f}", flush=True,
                )

    print(f"\nResultados individuais: {caminho_individuais}")
    print(f"Resultados consolidados: {caminho_consolidados}")
    print("Uma nova execução substitui apenas os dois CSVs deste experimento.")
    print("Percentuais sem candidatas ficam vazios no CSV, pois não são definidos.")


if __name__ == "__main__":
    main()
