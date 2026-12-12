"""Lê o grafo, constrói uma arborescência e instala suas prensas ótimas."""

import argparse
from time import perf_counter

from grafo import ler_grafo
from construcao import construir_arborescencia
from mochila import instalar_prensas


def main():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("instancia", help="Caminho do arquivo .dat")
    argumentos.add_argument("--alpha", type=float, default=0.5, help="Randomização entre 0 e 1 (padrão: 0.5)")
    parametros = argumentos.parse_args()
    caminho = parametros.instancia
    alpha = parametros.alpha

    print("Etapa 1: leitura da instância e representação do grafo")
    grafo = ler_grafo(caminho)

    print("\nEtapa 2: construção gulosa randomizada da arborescência")
    arborescencia_inicial = construir_arborescencia(grafo, alpha)

    print("\nEtapa 3: instalação ótima das prensas pela mochila 0-1")
    inicio_mochila = perf_counter()
    arborescencia_com_prensas = instalar_prensas(grafo, arborescencia_inicial)
    tempo_mochila = perf_counter() - inicio_mochila

    pred = arborescencia_inicial["pred"]
    arcos_selecionados = [
        identificador for identificador in pred
        if identificador is not None
    ]
    custo_normal_total = sum(
        grafo["arcos"][i]["custo_normal"]
        for i in arcos_selecionados
    )

    print("\nResultado da construção:")
    print(f"Alpha: {alpha}")
    print(f"Escritórios: {grafo['n']}")
    print(f"Arcos disponíveis: {grafo['m']}")
    print(f"Arcos selecionados: {len(arcos_selecionados)}")
    print(f"Arcos esperados: {grafo['n'] - 1}")
    print(f"Custo normal total: {custo_normal_total}")

    print("\nVerificações:")
    print(f"Quantidade correta de arcos: {len(arcos_selecionados) == grafo['n'] - 1}")
    print(f"Raiz sem predecessor: {pred[grafo['raiz']] is None}")
    print(f"Prensas na arborescência original: {sum(arborescencia_inicial['prensa'])}")

    custo_com_prensas = 0
    orcamento_utilizado = 0
    for escritorio in range(1, grafo["n"] + 1):
        if escritorio == grafo["raiz"]:
            continue
        identificador = arborescencia_com_prensas["pred"][escritorio]
        arco = grafo["arcos"][identificador]
        if arborescencia_com_prensas["prensa"][escritorio]:
            custo_com_prensas += arco["custo_prensa"]
            orcamento_utilizado += arco["custo_instalacao"]
        else:
            custo_com_prensas += arco["custo_normal"]

    economia_absoluta = custo_normal_total - custo_com_prensas
    print("\nResultado da instalação das prensas:")
    print(f"Custo inicial: {custo_normal_total}")
    print(f"Custo após as prensas: {custo_com_prensas}")
    print(f"Economia absoluta: {economia_absoluta}")
    if custo_normal_total != 0:
        print(f"Economia percentual: {100 * economia_absoluta / custo_normal_total:.2f}%")
    else:
        print("Economia percentual: não definida (custo inicial zero)")
    print(f"Prensas instaladas: {sum(arborescencia_com_prensas['prensa'])}")
    print(f"Orçamento disponível: {grafo['orcamento']}")
    print(f"Orçamento utilizado: {orcamento_utilizado}")
    print(f"Tempo da mochila: {tempo_mochila:.6f} segundos")


if __name__ == "__main__":
    main()
