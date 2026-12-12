"""Construção gulosa randomizada de uma arborescência IOAD."""

from random import choice


def construir_arborescencia(grafo, alpha):
    if not 0 <= alpha <= 1:
        raise ValueError("Alpha deve estar entre 0 e 1.")

    pred = [None] * (grafo["n"] + 1)
    prensa = [False] * (grafo["n"] + 1)
    conectados = {grafo["raiz"]}

    while len(conectados) < grafo["n"]:
        # Candidatos saem da parte conectada e chegam a um novo escritório.
        candidatos = []
        for escritorio in conectados:
            for identificador in grafo["saida"][escritorio]:
                arco = grafo["arcos"][identificador]
                if arco["destino"] not in conectados:
                    candidatos.append(identificador)

        if not candidatos:
            raise ValueError("Não é possível conectar todos os escritórios à raiz.")

        custo_minimo = min(grafo["arcos"][identificador]["custo_normal"] for identificador in candidatos)
        custo_maximo = max(grafo["arcos"][identificador]["custo_normal"] for identificador in candidatos)
        limite_rcl = custo_minimo + alpha * (custo_maximo - custo_minimo)
        rcl = [
            identificador for identificador in candidatos
            if grafo["arcos"][identificador]["custo_normal"] <= limite_rcl
        ]

        arco_escolhido = choice(rcl)
        novo_escritorio = grafo["arcos"][arco_escolhido]["destino"]
        pred[novo_escritorio] = arco_escolhido
        conectados.add(novo_escritorio)

    return {"pred": pred, "prensa": prensa}
