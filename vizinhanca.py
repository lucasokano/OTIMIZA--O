"""Geração de trocas de predecessor, sem avaliar custos nem alterar a solução."""


def gerar_vizinhanca(grafo, arborescencia):
    """Recebe uma árvore válida; cada troca retornada é (escritório, novo arco)."""
    pred = arborescencia["pred"]
    trocas_validas = []
    trocas_candidatas = 0
    trocas_invalidas = 0

    for escritorio in range(1, grafo["n"] + 1):
        if escritorio == grafo["raiz"]:
            continue
        for identificador in grafo["entrada"][escritorio]:
            if identificador == pred[escritorio]:
                continue
            trocas_candidatas += 1

            # Se a nova origem estiver na subárvore do escritório, haverá ciclo.
            origem = grafo["arcos"][identificador]["origem"]
            while origem != grafo["raiz"] and origem != escritorio:
                origem = grafo["arcos"][pred[origem]]["origem"]

            if origem == escritorio:
                trocas_invalidas += 1
            else:
                trocas_validas.append((escritorio, identificador))

    return {
        "trocas_candidatas": trocas_candidatas,
        "trocas_validas": trocas_validas,
        "trocas_invalidas": trocas_invalidas,
    }
