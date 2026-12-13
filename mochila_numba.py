"""Mochila exata com o mesmo algoritmo de mochila.py e núcleo compilado."""

from operator import index

import numpy as np
from numba import njit


@njit
def _resolver_mochila(pesos, beneficios, orcamento):
    """Tempo O(KB) e memória O(KB), sem paralelismo nem cache entre chamadas."""
    quantidade = len(pesos)
    economias = np.zeros(orcamento + 1, dtype=np.int64)
    escolhas = np.zeros((quantidade, orcamento + 1), dtype=np.uint8)
    for indice in range(quantidade):
        peso = pesos[indice]
        beneficio = beneficios[indice]
        for capacidade in range(orcamento, peso - 1, -1):
            economia_com_prensa = economias[capacidade - peso] + beneficio
            if economia_com_prensa > economias[capacidade]:
                economias[capacidade] = economia_com_prensa
                escolhas[indice, capacidade] = 1

    selecionadas = np.zeros(quantidade, dtype=np.uint8)
    capacidade = orcamento
    for indice in range(quantidade - 1, -1, -1):
        if escolhas[indice, capacidade]:
            selecionadas[indice] = 1
            capacidade -= pesos[indice]
    return economias[orcamento], selecionadas


def instalar_prensas(grafo, arborescencia, retornar_economia=False):
    """Mesma interface da versão original; rejeita valores fora de int64."""
    orcamento = index(grafo["orcamento"])
    pred = arborescencia["pred"]
    if len(pred) != grafo["n"] + 1:
        raise ValueError("O vetor pred deve possuir n+1 posições.")
    if orcamento < 0:
        raise ValueError("O orçamento não pode ser negativo.")
    limite_valores = np.iinfo(np.int64)
    limite_indices = np.iinfo(np.intp).max
    if orcamento > min(limite_valores.max, limite_indices - 1):
        raise OverflowError("Orçamento fora do intervalo suportado pelo núcleo.")

    escritorios = [j for j in range(1, grafo["n"] + 1) if j != grafo["raiz"]]
    if len(escritorios) > limite_indices // (orcamento + 1):
        raise OverflowError("Dimensões da matriz de decisões excedem o intervalo de índices.")
    pesos = []
    beneficios = []
    soma_beneficios_positivos = 0
    for escritorio in escritorios:
        identificador = pred[escritorio]
        if type(identificador) is not int or not 0 <= identificador < len(grafo["arcos"]):
            raise ValueError(f"Predecessor ausente ou inválido no escritório {escritorio}.")
        arco = grafo["arcos"][identificador]
        if arco["destino"] != escritorio:
            raise ValueError(f"O arco predecessor não chega ao escritório {escritorio}.")
        peso = index(arco["custo_instalacao"])
        # A subtração ocorre com inteiros Python, antes da conversão para int64.
        beneficio = index(arco["custo_normal"]) - index(arco["custo_prensa"])
        if peso < 0:
            raise ValueError("O custo de instalação não pode ser negativo.")
        if peso > limite_valores.max or not limite_valores.min <= beneficio <= limite_valores.max:
            raise OverflowError("Peso ou benefício fora do intervalo de int64.")
        soma_beneficios_positivos += max(0, beneficio)
        if soma_beneficios_positivos > limite_valores.max:
            raise OverflowError("A soma dos benefícios positivos pode causar overflow em int64.")
        pesos.append(peso)
        beneficios.append(beneficio)

    economia, selecionadas = _resolver_mochila(
        np.asarray(pesos, dtype=np.int64),
        np.asarray(beneficios, dtype=np.int64),
        orcamento,
    )
    prensa = [False] * (grafo["n"] + 1)
    for indice, escritorio in enumerate(escritorios):
        prensa[escritorio] = bool(selecionadas[indice])
    nova_arborescencia = {"pred": pred.copy(), "prensa": prensa}
    if retornar_economia:
        return nova_arborescencia, int(economia)
    return nova_arborescencia
