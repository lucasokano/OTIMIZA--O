"""Lê uma instância IOAD e constrói uma arborescência para conferência."""

import argparse

from grafo import ler_grafo
from construcao import construir_arborescencia


def main():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("instancia", help="Caminho do arquivo .dat")
    argumentos.add_argument("--alpha", type=float, default=0.5, help="Randomização entre 0 e 1 (padrão: 0.5)")
    parametros = argumentos.parse_args()
    caminho = parametros.instancia
    alpha = parametros.alpha

    print("Etapa 1: leitura da instância e representação do grafo")
    grafo = ler_grafo(caminho)

    print(f"Escritórios: {grafo['n']}")
    print(f"Arcos: {grafo['m']}")
    print(f"Raiz: {grafo['raiz']}")
    print(f"Orçamento: {grafo['orcamento']}")

    print("\nLista de arcos (identificador: dados):")
    for identificador, arco in enumerate(grafo["arcos"]):
        print(f"{identificador}: {arco}")

    print("\nArcos de entrada por escritório:")
    for escritorio in range(1, grafo["n"] + 1):
        print(f"{escritorio}: {grafo['entrada'][escritorio]}")

    print("\nArcos de saída por escritório:")
    for escritorio in range(1, grafo["n"] + 1):
        print(f"{escritorio}: {grafo['saida'][escritorio]}")

    print("\nEtapa 2: construção gulosa randomizada da arborescência")
    arborescencia_inicial = construir_arborescencia(grafo, alpha)

    print(f"Alpha: {alpha}")
    print(f"Predecessores (identificadores dos arcos): {arborescencia_inicial['pred']}")
    print(f"Prensas: {arborescencia_inicial['prensa']}")
    print("\nArcos da arborescência:")
    custo_normal_total = 0
    for escritorio in range(1, grafo["n"] + 1):
        if escritorio == grafo["raiz"]:
            continue
        identificador = arborescencia_inicial["pred"][escritorio]
        arco = grafo["arcos"][identificador]
        custo_normal_total += arco["custo_normal"]
        print(
            f"Arco {identificador}: {arco['origem']} -> {arco['destino']} "
            f"| custo normal: {arco['custo_normal']}"
        )
    print(f"Custo normal total: {custo_normal_total}")


if __name__ == "__main__":
    main()
