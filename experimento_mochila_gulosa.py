"""Compara a gulosa e a Numba em 72 árvores, com medições em lotes."""

import argparse
from collections import defaultdict
from copy import deepcopy
from importlib.metadata import version
from math import ceil
from pathlib import Path
import platform
import random
from statistics import mean, stdev
from time import perf_counter

from construcao import construir_arborescencia
from grafo import ler_grafo
from mochila_gulosa import instalar_prensas_gulosa
from mochila_numba import instalar_prensas
from registro_experimento import salvar_csv, salvar_json


def medir(funcao, grafo, arvore, duracao_alvo=0.03, lotes=5):
    """Calibra repetições e mede cinco lotes; retorna tempo médio por chamada."""
    inicio = perf_counter()
    resposta = funcao(grafo, arvore, retornar_economia=True)
    piloto = perf_counter() - inicio
    repeticoes = max(1, min(10000, ceil(duracao_alvo / max(piloto, 1e-9))))
    tempos = []
    for _ in range(lotes):
        inicio = perf_counter()
        for _ in range(repeticoes):
            resposta = funcao(grafo, arvore, retornar_economia=True)
        tempos.append((perf_counter() - inicio) / repeticoes)
    return resposta, mean(tempos), stdev(tempos), repeticoes


def resumir(registros):
    grupos = defaultdict(list)
    for registro in registros:
        grupos[(registro["instancia"], registro["alpha"])].append(registro)
    metricas = [chave for chave in registros[0] if chave not in
                ("instancia", "alpha", "semente", "ordem_medicao")]
    resumos = []
    for (nome, alpha), grupo in sorted(grupos.items()):
        resumo = {"instancia": nome, "alpha": alpha, "execucoes": len(grupo)}
        for metrica in metricas:
            valores = [r[metrica] for r in grupo if r[metrica] is not None]
            for sufixo, funcao in (("minimo", min), ("maximo", max), ("medio", mean)):
                resumo[f"{metrica}_{sufixo}"] = funcao(valores) if valores else None
            resumo[f"{metrica}_desvio_padrao_amostral"] = stdev(valores) if len(valores) > 1 else None
        resumo["fator_razao_tempos_totais"] = sum(r["tempo_exato_segundos"] for r in grupo) / sum(r["tempo_guloso_segundos"] for r in grupo)
        resumos.append(resumo)
    return resumos


def main():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--resultados", type=Path, default=Path(__file__).resolve().parent / "resultados")
    pasta = argumentos.parse_args().resultados
    caminhos = [pasta / f"comparacao_mochila_gulosa_{sufixo}" for sufixo in
                ("individuais.csv", "consolidados.csv", "metadados.json")]
    if any(c.exists() for c in caminhos):
        raise FileExistsError("Resultados existentes; use --resultados com outra pasta.")
    # Compilação e primeira execução fora das medições das instâncias.
    exemplo = {"n": 1, "raiz": 1, "orcamento": 0, "arcos": []}
    inicio = perf_counter()
    instalar_prensas(exemplo, {"pred": [None, None], "prensa": [False, False]})
    aquecimento = perf_counter() - inicio
    registros = []
    print(f"Aquecimento Numba (inclui compilação): {aquecimento:.6f} s", flush=True)
    for numero in range(1, 13):
        nome = f"ioad{numero:02d}"
        grafo = ler_grafo(Path(__file__).resolve().parent / "ioad" / f"{nome}.dat")
        for alpha in (0, 0.5):
            for semente in (0, 1, 2):
                random.seed(semente)
                arvore = construir_arborescencia(grafo, alpha)
                copia = deepcopy(arvore)
                ordem = ("exato", "guloso") if len(registros) % 2 == 0 else ("guloso", "exato")
                resultados = {}
                for metodo in ordem:
                    funcao = instalar_prensas if metodo == "exato" else instalar_prensas_gulosa
                    resultados[metodo] = medir(funcao, grafo, arvore)
                normal = sum(grafo["arcos"][i]["custo_normal"] for i in arvore["pred"] if i is not None)
                registro = {"instancia": nome, "alpha": alpha, "semente": semente,
                            "ordem_medicao": "_".join(ordem), "custo_normal": normal}
                for metodo in ("exato", "guloso"):
                    (solucao, economia), tempo, desvio, repeticoes = resultados[metodo]
                    gasto = sum(grafo["arcos"][solucao["pred"][j]]["custo_instalacao"]
                                for j in range(1, grafo["n"] + 1) if solucao["prensa"][j])
                    assert gasto <= grafo["orcamento"] and solucao["pred"] == arvore["pred"]
                    registro.update({f"custo_{metodo}": normal - economia, f"economia_{metodo}": economia,
                                     f"orcamento_utilizado_{metodo}": gasto, f"prensas_{metodo}": sum(solucao["prensa"]),
                                     f"tempo_{metodo}_segundos": tempo, f"desvio_tempo_lotes_{metodo}": desvio,
                                     f"repeticoes_por_lote_{metodo}": repeticoes})
                assert arvore == copia
                assert 0 <= registro["economia_guloso"] <= registro["economia_exato"]
                registro["economia_otima_alcancada_percentual"] = (100 * registro["economia_guloso"] / registro["economia_exato"]
                                                                  if registro["economia_exato"] else None)
                registro["desvio_custo_percentual"] = (100 * (registro["custo_guloso"] - registro["custo_exato"]) / registro["custo_exato"]
                                                       if registro["custo_exato"] else None)
                registro["fator_aceleracao"] = registro["tempo_exato_segundos"] / registro["tempo_guloso_segundos"]
                registros.append(registro)
                print(f"{nome} alpha={alpha} semente={semente}: desvio={registro['desvio_custo_percentual']:.4f}% aceleração={registro['fator_aceleracao']:.2f}x", flush=True)
    salvar_csv(caminhos[0], list(registros[0]), registros)
    resumos = resumir(registros)
    salvar_csv(caminhos[1], list(resumos[0]), resumos)
    salvar_json(caminhos[2], {
        "python": platform.python_version(), "numpy": version("numpy"), "numba": version("numba"),
        "llvmlite": version("llvmlite"), "sistema": platform.platform(), "processador": platform.processor(),
        "aquecimento_numba_incluindo_compilacao_segundos": aquecimento,
        "arvores": len(registros), "lotes_por_medicao": 5, "duracao_alvo_lote_segundos": 0.03,
        "calibracao": "Uma chamada piloto não contabilizada; repetições=ceil(0.03/tempo_piloto), entre 1 e 10000",
        "tempo_reportado": "Média dos cinco tempos por chamada; função completa, sem construção/leitura/comparação",
        "execucao": "Sequencial, um processo; ordem alternada; sem paralelismo",
        "razoes_indefinidas": "Campo vazio quando o denominador é zero",
        "desempate_gulosa": "Menor escritório; razões exatas com fractions.Fraction",
    })
    print("\nArquivos gerados:")
    for caminho in caminhos:
        print(caminho)


if __name__ == "__main__":
    main()
