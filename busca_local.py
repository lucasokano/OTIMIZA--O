"""Avaliação isolada de uma troca válida, sem aceitar ou rejeitar movimentos."""

from mochila import instalar_prensas


def avaliar_troca(grafo, solucao_atual, troca, soma_custos_normais=None):
    """Avalia (escritório, novo arco), conforme gerar_vizinhanca.

    A troca deve ser válida para a árvore atual. Se a soma normal já tiver sido
    calculada, o chamador pode fornecê-la; caso contrário, ela é calculada em O(n).
    A atualização dessa soma após a troca custa O(1), em ambos os casos.
    """
    escritorio, novo_identificador = troca
    identificador_removido = solucao_atual["pred"][escritorio]
    arco_removido = grafo["arcos"][identificador_removido]
    arco_inserido = grafo["arcos"][novo_identificador]

    if soma_custos_normais is None:
        soma_custos_normais = sum(
            grafo["arcos"][solucao_atual["pred"][j]]["custo_normal"]
            for j in range(1, grafo["n"] + 1) if j != grafo["raiz"]
        )
    soma_candidata = (
        soma_custos_normais - arco_removido["custo_normal"] + arco_inserido["custo_normal"]
    )

    candidata = {
        "pred": solucao_atual["pred"].copy(),
        "prensa": solucao_atual["prensa"].copy(),
    }
    candidata["pred"][escritorio] = novo_identificador
    candidata, economia = instalar_prensas(grafo, candidata, retornar_economia=True)
    custo_candidata = soma_candidata - economia
    return candidata, custo_candidata
