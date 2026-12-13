"""Avaliação de trocas e busca local por primeira melhoria estrita."""

from time import perf_counter

from mochila import instalar_prensas
from vizinhanca import gerar_vizinhanca


def avaliar_troca(grafo, solucao_atual, troca, soma_custos_normais=None, estatisticas=None, instalador=None):
    """Avalia (escritório, novo arco), conforme gerar_vizinhanca.

    A troca deve ser válida para a árvore atual. Se a soma normal já tiver sido
    calculada, o chamador pode fornecê-la; caso contrário, ela é calculada em O(n).
    A atualização dessa soma após a troca custa O(1), em ambos os casos.
    instalador opcional escolhe a mochila; o padrão continua sendo Python.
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
    inicio_mochila = perf_counter()
    funcao_instalacao = instalar_prensas if instalador is None else instalador
    candidata, economia = funcao_instalacao(grafo, candidata, retornar_economia=True)
    if estatisticas is not None:
        estatisticas["tempo_mochila_segundos"] = estatisticas.get("tempo_mochila_segundos", 0.0) + perf_counter() - inicio_mochila
        estatisticas["chamadas_mochila"] = estatisticas.get("chamadas_mochila", 0) + 1
    custo_candidata = soma_candidata - economia
    return candidata, custo_candidata


def calcular_custo(grafo, solucao):
    return sum(
        grafo["arcos"][solucao["pred"][j]]["custo_prensa" if solucao["prensa"][j] else "custo_normal"]
        for j in range(1, grafo["n"] + 1) if j != grafo["raiz"]
    )


def fazer_busca_local(grafo, arborescencia, prazo_limite, estatisticas=None, instalador=None):
    """Retorna a melhor árvore; prazo_limite é um instante de perf_counter.

    O argumento opcional estatisticas recebe contadores e melhorias. Cada instante
    do histórico também usa perf_counter. Uma varredura completa é aquela não
    interrompida por aceitação de uma melhoria nem pelo prazo.
    instalador opcional permite reutilizar a mesma busca com outra mochila.
    """
    inicio = perf_counter()
    atual = {"pred": arborescencia["pred"].copy(), "prensa": arborescencia["prensa"].copy()}
    custo_atual = calcular_custo(grafo, atual)
    soma_normal = sum(
        grafo["arcos"][atual["pred"][j]]["custo_normal"]
        for j in range(1, grafo["n"] + 1) if j != grafo["raiz"]
    )
    if estatisticas is None:
        estatisticas = {}
    estatisticas.update({
        "custo_inicial": custo_atual, "trocas_validas_avaliadas": 0,
        "trocas_aceitas": 0, "varreduras_iniciadas": 0, "varreduras_completas": 0,
        "tempo_mochila_segundos": 0.0, "chamadas_mochila": 0, "melhorias": [],
    })
    motivo = None

    while motivo is None:
        if perf_counter() >= prazo_limite:
            motivo = "tempo"
            break
        estatisticas["varreduras_iniciadas"] += 1
        vizinhanca = gerar_vizinhanca(grafo, atual)
        melhorou = False
        for troca in vizinhanca["trocas_validas"]:
            if perf_counter() >= prazo_limite:
                motivo = "tempo"
                break
            escritorio, novo_identificador = troca
            identificador_removido = atual["pred"][escritorio]
            if instalador is None:
                candidata, custo_candidata = avaliar_troca(grafo, atual, troca, soma_normal, estatisticas)
            else:
                candidata, custo_candidata = avaliar_troca(
                    grafo, atual, troca, soma_normal, estatisticas, instalador=instalador
                )
            estatisticas["trocas_validas_avaliadas"] += 1
            if custo_candidata < custo_atual:
                soma_normal += (
                    grafo["arcos"][novo_identificador]["custo_normal"]
                    - grafo["arcos"][identificador_removido]["custo_normal"]
                )
                estatisticas["melhorias"].append({
                    "instante": perf_counter(), "custo_anterior": custo_atual,
                    "custo": custo_candidata, "escritorio": escritorio,
                    "arco_removido": identificador_removido, "arco_inserido": novo_identificador,
                })
                atual = candidata
                custo_atual = custo_candidata
                estatisticas["trocas_aceitas"] += 1
                melhorou = True
                break  # Primeira melhoria: descarta a vizinhança antiga e recomeça.
        if motivo is None and not melhorou:
            if perf_counter() >= prazo_limite:
                motivo = "tempo"
            else:
                estatisticas["varreduras_completas"] += 1
                motivo = "otimo_local"

    fim = perf_counter()
    estatisticas.update({
        "custo_final": custo_atual, "motivo_encerramento": motivo,
        "tempo_busca_local_segundos": fim - inicio,
        "excedente_prazo_segundos": max(0.0, fim - prazo_limite),
    })
    return atual
