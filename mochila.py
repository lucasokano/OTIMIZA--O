"""Escolha exata das prensas por programação dinâmica da mochila 0-1."""


def instalar_prensas(grafo, arborescencia, retornar_economia=False):
    """Retorna uma nova solução; opcionalmente retorna também a economia ótima."""
    orcamento = grafo["orcamento"]
    pred = arborescencia["pred"]
    if len(pred) != grafo["n"] + 1:
        raise ValueError("O vetor pred deve possuir n+1 posições.")
    if orcamento < 0:
        raise ValueError("O orçamento não pode ser negativo.")

    escritorios = [j for j in range(1, grafo["n"] + 1) if j != grafo["raiz"]]
    arcos_selecionados = []
    for escritorio in escritorios:
        identificador = pred[escritorio]
        if type(identificador) is not int or not 0 <= identificador < len(grafo["arcos"]):
            raise ValueError(f"Predecessor ausente ou inválido no escritório {escritorio}.")
        arco = grafo["arcos"][identificador]
        if arco["destino"] != escritorio:
            raise ValueError(f"O arco predecessor não chega ao escritório {escritorio}.")
        if arco["custo_instalacao"] < 0:
            raise ValueError("O custo de instalação não pode ser negativo.")
        arcos_selecionados.append(arco)

    # economias[w]: melhor economia com os itens já processados e orçamento w.
    economias = [0] * (orcamento + 1)
    escolhas = []
    for arco in arcos_selecionados:
        peso = arco["custo_instalacao"]
        beneficio = arco["custo_normal"] - arco["custo_prensa"]
        # Um byte por capacidade registra se este item melhorou a solução.
        escolheu = bytearray(orcamento + 1)
        for capacidade in range(orcamento, peso - 1, -1):
            # Ordem decrescente impede usar a mesma prensa mais de uma vez.
            economia_com_prensa = economias[capacidade - peso] + beneficio
            if economia_com_prensa > economias[capacidade]:
                economias[capacidade] = economia_com_prensa
                escolheu[capacidade] = 1
        escolhas.append(escolheu)

    # Retrocesso: recupera as prensas da solução de maior economia.
    prensa = [False] * (grafo["n"] + 1)
    capacidade = orcamento
    for indice in range(len(arcos_selecionados) - 1, -1, -1):
        if escolhas[indice][capacidade]:
            prensa[escritorios[indice]] = True
            capacidade -= arcos_selecionados[indice]["custo_instalacao"]

    # Os dois vetores são novos: a arborescência recebida permanece intacta.
    nova_arborescencia = {"pred": pred.copy(), "prensa": prensa}
    if retornar_economia:
        return nova_arborescencia, economias[orcamento]
    return nova_arborescencia
