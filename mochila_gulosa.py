"""Seleção gulosa de prensas pela razão benefício/custo de instalação."""

from fractions import Fraction


def instalar_prensas_gulosa(grafo, arborescencia, retornar_economia=False):
    """Retorna uma cópia; desempata razões iguais pelo menor escritório."""
    pred = arborescencia["pred"]
    orcamento = grafo["orcamento"]
    if len(pred) != grafo["n"] + 1:
        raise ValueError("O vetor pred deve possuir n+1 posições.")
    if orcamento < 0:
        raise ValueError("O orçamento não pode ser negativo.")
    prensa = [False] * (grafo["n"] + 1)
    itens = []
    economia = 0
    for escritorio in range(1, grafo["n"] + 1):
        if escritorio == grafo["raiz"]:
            continue
        identificador = pred[escritorio]
        if type(identificador) is not int or not 0 <= identificador < len(grafo["arcos"]):
            raise ValueError(f"Predecessor ausente ou inválido no escritório {escritorio}.")
        arco = grafo["arcos"][identificador]
        if arco["destino"] != escritorio:
            raise ValueError(f"O arco predecessor não chega ao escritório {escritorio}.")
        peso = arco["custo_instalacao"]
        beneficio = arco["custo_normal"] - arco["custo_prensa"]
        if peso < 0:
            raise ValueError("O custo de instalação não pode ser negativo.")
        if beneficio <= 0:
            continue
        if peso == 0:
            prensa[escritorio] = True
            economia += beneficio
        else:
            # Frações evitam erros de arredondamento na ordenação das razões.
            itens.append((-Fraction(beneficio, peso), escritorio, peso, beneficio))
    itens.sort()
    for _, escritorio, peso, beneficio in itens:
        if peso <= orcamento:
            prensa[escritorio] = True
            orcamento -= peso
            economia += beneficio
    solucao = {"pred": pred.copy(), "prensa": prensa}
    if retornar_economia:
        return solucao, economia
    return solucao
