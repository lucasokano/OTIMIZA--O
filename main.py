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

    print("\nEtapa 2: construção gulosa randomizada da arborescência")
    arborescencia_inicial = construir_arborescencia(grafo, alpha)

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
    print(f"Prensas instaladas: {sum(arborescencia_inicial['prensa'])}")


if __name__ == "__main__":
    main()
