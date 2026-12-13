"""Lê o grafo, constrói uma arborescência e instala suas prensas ótimas."""

import argparse
from math import isfinite
from time import perf_counter

from grafo import ler_grafo
from construcao import construir_arborescencia
from mochila import instalar_prensas
from busca_local import fazer_busca_local


def main():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("instancia", help="Caminho do arquivo .dat")
    argumentos.add_argument("--alpha", type=float, default=0.5, help="Randomização entre 0 e 1 (padrão: 0.5)")
    argumentos.add_argument("--tempo-maximo", type=float, default=30, help="Prazo global em segundos desde o início da construção (padrão: 30)")
    parametros = argumentos.parse_args()
    caminho = parametros.instancia
    alpha = parametros.alpha
    if not isfinite(parametros.tempo_maximo) or parametros.tempo_maximo < 0:
        argumentos.error("--tempo-maximo deve ser finito e não negativo")

    print("Etapa 1: leitura da instância e representação do grafo")
    grafo = ler_grafo(caminho)

    print("\nEtapa 2: construção gulosa randomizada da arborescência")
    inicio_execucao = perf_counter()
    prazo_limite = inicio_execucao + parametros.tempo_maximo
    arborescencia_inicial = construir_arborescencia(grafo, alpha)

    print("\nEtapa 3: instalação ótima das prensas pela mochila 0-1")
    inicio_mochila = perf_counter()
    arborescencia_com_prensas = instalar_prensas(grafo, arborescencia_inicial)
    tempo_mochila = perf_counter() - inicio_mochila

    print("\nEtapa 4: busca local por primeira melhoria")
    estatisticas_busca = {}
    solucao_apos_busca_local = fazer_busca_local(
        grafo, arborescencia_com_prensas, prazo_limite, estatisticas=estatisticas_busca
    )
    tempo_total = perf_counter() - inicio_execucao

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

    print("\nResultado da busca local:")
    print(f"Custo antes da busca: {custo_com_prensas}")
    print(f"Custo após a busca: {estatisticas_busca['custo_final']}")
    print(f"Redução absoluta: {custo_com_prensas - estatisticas_busca['custo_final']}")
    if custo_com_prensas:
        print(f"Redução percentual: {100 * (custo_com_prensas - estatisticas_busca['custo_final']) / custo_com_prensas:.2f}%")
    else:
        print("Redução percentual: não definida (custo inicial zero)")
    print(f"Prensas na solução final: {sum(solucao_apos_busca_local['prensa'])}")
    print(f"Trocas válidas avaliadas: {estatisticas_busca['trocas_validas_avaliadas']}")
    print(f"Trocas aceitas: {estatisticas_busca['trocas_aceitas']}")
    print(f"Varreduras completas: {estatisticas_busca['varreduras_completas']}")
    print(f"Tempo nas mochilas da busca: {estatisticas_busca['tempo_mochila_segundos']:.6f} segundos")
    print(f"Tempo total desde a construção: {tempo_total:.6f} segundos")
    print(f"Motivo de encerramento: {estatisticas_busca['motivo_encerramento']}")
    print(f"Excedente do prazo: {estatisticas_busca['excedente_prazo_segundos']:.6f} segundos")


if __name__ == "__main__":
    main()
