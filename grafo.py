"""Leitura da instância e representação do grafo IOAD."""


def ler_grafo(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        cabecalho = arquivo.readline().split()
        if len(cabecalho) != 4:
            raise ValueError("O cabeçalho deve conter n, m, raiz e orçamento.")
        n, m, raiz, orcamento = map(int, cabecalho)

        if n < 1 or m < 0 or orcamento < 0:
            raise ValueError("Número de escritórios, arcos ou orçamento inválido.")
        if not 1 <= raiz <= n:
            raise ValueError("A raiz deve estar entre 1 e n.")

        arcos = []
        # A posição zero não é utilizada: os escritórios vão de 1 a n.
        entrada = [[] for _ in range(n + 1)]
        saida = [[] for _ in range(n + 1)]

        for numero_linha, linha in enumerate(arquivo, start=2):
            if not linha.strip():
                continue
            campos = linha.split()
            if len(campos) != 5:
                raise ValueError(f"Linha {numero_linha}: esperados cinco inteiros.")
            origem, destino, custo_normal, custo_prensa, custo_instalacao = map(int, campos)
            if not (1 <= origem <= n and 1 <= destino <= n):
                raise ValueError(f"Linha {numero_linha}: escritório fora do intervalo de 1 a n.")

            identificador = len(arcos)
            arcos.append({
                "origem": origem,
                "destino": destino,
                "custo_normal": custo_normal,
                "custo_prensa": custo_prensa,
                "custo_instalacao": custo_instalacao,
            })
            entrada[destino].append(identificador)
            saida[origem].append(identificador)

        if len(arcos) != m:
            raise ValueError(f"Esperados {m} arcos, mas foram lidos {len(arcos)}.")

    return {
        "n": n,
        "m": m,
        "raiz": raiz,
        "orcamento": orcamento,
        "arcos": arcos,
        "entrada": entrada,
        "saida": saida,
    }
