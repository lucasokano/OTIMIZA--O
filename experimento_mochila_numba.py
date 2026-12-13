"""Compara Python e Numba em 24 árvores, sequencialmente e sem busca local."""

import argparse
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from importlib.metadata import version
import platform
from pathlib import Path
import random
from statistics import mean, stdev
from time import perf_counter
from uuid import uuid4

import numpy as np
from numba import types

from construcao import construir_arborescencia
from grafo import ler_grafo
from mochila import instalar_prensas as instalar_original
from mochila_numba import _resolver_mochila, instalar_prensas as instalar_numba
from registro_experimento import salvar_csv, salvar_json


def medir_compilacao():
    """Mede a compilação explicitamente, sem executar uma mochila nesse tempo."""
    if _resolver_mochila.signatures:
        raise RuntimeError("Use um processo Python novo para medir a compilação inicial.")
    assinatura = (types.int64[::1], types.int64[::1], types.int64)
    inicio = perf_counter()
    _resolver_mochila.compile(assinatura)
    tempo_compilacao = perf_counter() - inicio
    # Aquecimento de execução separado da compilação e das 24 árvores medidas.
    inicio = perf_counter()
    economia, selecionadas = _resolver_mochila(
        np.asarray([1, 2], dtype=np.int64), np.asarray([2, 3], dtype=np.int64), 3
    )
    tempo_aquecimento = perf_counter() - inicio
    if economia != 5 or selecionadas.tolist() != [1, 1]:
        raise AssertionError("Resultado inesperado durante o aquecimento.")
    return tempo_compilacao, tempo_aquecimento


def calcular_custo(grafo, solucao):
    return sum(
        grafo["arcos"][solucao["pred"][j]]["custo_prensa" if solucao["prensa"][j] else "custo_normal"]
        for j in range(1, grafo["n"] + 1) if j != grafo["raiz"]
    )


def main():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--resultados", type=Path, default=Path(__file__).resolve().parent / "resultados")
    pasta_resultados = argumentos.parse_args().resultados
    pasta_resultados.mkdir(parents=True, exist_ok=True)
    caminho_individuais = pasta_resultados / "comparacao_mochila_numba_individuais.csv"
    caminho_consolidados = pasta_resultados / "comparacao_mochila_numba_consolidados.csv"
    caminho_metadados = pasta_resultados / "comparacao_mochila_numba_metadados.json"
    if any(p.exists() for p in (caminho_individuais, caminho_consolidados, caminho_metadados)):
        raise FileExistsError("Resultados já existentes; use --resultados com outra pasta para uma nova medição.")

    identificador = uuid4().hex
    compilacao, aquecimento = medir_compilacao()
    print(f"Compilação inicial do núcleo: {compilacao:.6f} s")
    print(f"Primeira execução de aquecimento: {aquecimento:.6f} s")
    print("Medições sequenciais da função completa, após aquecimento; nenhuma busca local.")
    print("Instância Alpha Semente    Python (s)     Numba (s)   Aceleração", flush=True)
    registros = []
    pasta_instancias = Path(__file__).resolve().parent / "ioad"
    for numero in range(1, 5):
        nome = f"ioad{numero:02d}"
        grafo = ler_grafo(pasta_instancias / f"{nome}.dat")
        for alpha in (0, 0.5):
            for semente in (0, 1, 2):
                random.seed(semente)
                arvore = construir_arborescencia(grafo, alpha)
                copia_arvore = deepcopy(arvore)
                # Alterna a ordem para não medir sempre uma implementação primeiro.
                ordem = ("python", "numba") if len(registros) % 2 == 0 else ("numba", "python")
                respostas, tempos = {}, {}
                for implementacao in ordem:
                    funcao = instalar_original if implementacao == "python" else instalar_numba
                    inicio = perf_counter()
                    respostas[implementacao] = funcao(grafo, arvore, retornar_economia=True)
                    tempos[implementacao] = perf_counter() - inicio
                if arvore != copia_arvore:
                    raise AssertionError("A árvore recebida foi modificada.")
                solucao_original, economia_original = respostas["python"]
                solucao_numba, economia_numba = respostas["numba"]
                custo_original = calcular_custo(grafo, solucao_original)
                custo_numba = calcular_custo(grafo, solucao_numba)
                if solucao_original != solucao_numba or economia_original != economia_numba or custo_original != custo_numba:
                    raise AssertionError(f"Divergência entre as implementações: {nome}, {alpha}, {semente}.")
                gasto = sum(
                    grafo["arcos"][solucao_numba["pred"][j]]["custo_instalacao"]
                    for j in range(1, grafo["n"] + 1) if solucao_numba["prensa"][j]
                )
                if gasto > grafo["orcamento"]:
                    raise AssertionError("Orçamento excedido.")
                fator = tempos["python"] / tempos["numba"] if tempos["numba"] > 0 else None
                registros.append({
                    "id_experimento": identificador, "instancia": nome, "alpha": alpha,
                    "semente": semente, "n": grafo["n"], "B": grafo["orcamento"],
                    "ordem_medicao": "_".join(ordem),
                    "tempo_python_segundos": tempos["python"], "tempo_numba_segundos": tempos["numba"],
                    "fator_aceleracao": fator, "custo_python": custo_original, "custo_numba": custo_numba,
                    "economia_python": economia_original, "economia_numba": economia_numba,
                    "prensas_instaladas": sum(solucao_numba["prensa"]), "orcamento_utilizado": gasto,
                    "custos_iguais": custo_original == custo_numba,
                    "economias_iguais": economia_original == economia_numba,
                    "prensas_iguais": solucao_original["prensa"] == solucao_numba["prensa"],
                })
                texto_fator = f"{fator:.2f}x" if fator is not None else "indefinido"
                print(f"{nome:<9} {alpha:>4.1f} {semente:>7} {tempos['python']:>13.6f} {tempos['numba']:>13.6f} {texto_fator:>12}", flush=True)

    grupos = defaultdict(list)
    for registro in registros:
        grupos[(registro["instancia"], registro["alpha"])].append(registro)
    resumos = []
    for (nome, alpha), grupo in sorted(grupos.items()):
        resumo = {"id_experimento": identificador, "instancia": nome, "alpha": alpha, "execucoes": len(grupo)}
        for metrica in ("tempo_python_segundos", "tempo_numba_segundos", "fator_aceleracao"):
            valores = [r[metrica] for r in grupo if r[metrica] is not None]
            resumo[f"{metrica}_minimo"] = min(valores) if valores else None
            resumo[f"{metrica}_maximo"] = max(valores) if valores else None
            resumo[f"{metrica}_medio"] = mean(valores) if valores else None
            resumo[f"{metrica}_desvio_padrao_amostral"] = stdev(valores) if len(valores) > 1 else None
        soma_numba = sum(r["tempo_numba_segundos"] for r in grupo)
        resumo["fator_razao_tempos_totais"] = sum(r["tempo_python_segundos"] for r in grupo) / soma_numba if soma_numba else None
        resumo["tempo_compilacao_inicial_segundos"] = compilacao
        resumo["tempo_aquecimento_segundos"] = aquecimento
        resumo["resultados_iguais"] = all(r["custos_iguais"] and r["economias_iguais"] and r["prensas_iguais"] for r in grupo)
        resumos.append(resumo)

    pasta_codigo = Path(__file__).resolve().parent
    metadados = {
        "id_experimento": identificador, "python": platform.python_version(),
        "numpy": version("numpy"), "numba": version("numba"), "llvmlite": version("llvmlite"),
        "sistema": platform.platform(), "processador": platform.processor(),
        "tempo_compilacao_inicial_segundos": compilacao, "tempo_aquecimento_segundos": aquecimento,
        "metodo_compilacao": "CPUDispatcher.compile com assinatura explícita, sem executar a DP; sem cache em disco",
        "escopo_tempo": "Função completa: validação, conversão, alocação, DP e recuperação; sem leitura, construção ou comparação",
        "importacoes_fora_do_cronometro": True, "processos": 1, "paralelismo_numba": False,
        "arborescencias": len(registros), "chamadas_por_implementacao_por_arvore": 1,
        "ordem_alternada": True, "resultados_iguais": all(r["prensas_iguais"] for r in registros),
        "assinaturas_nopython": [str(s) for s in _resolver_mochila.nopython_signatures],
        "fontes_preservadas_sha256": {nome: sha256((pasta_codigo / nome).read_bytes()).hexdigest() for nome in ("mochila.py", "main.py", "busca_local.py")},
    }
    salvar_csv(caminho_individuais, list(registros[0]), registros)
    salvar_csv(caminho_consolidados, list(resumos[0]), resumos)
    salvar_json(caminho_metadados, metadados)
    print(f"\nResultados individuais: {caminho_individuais}")
    print(f"Resultados consolidados: {caminho_consolidados}")
    print(f"Compilação, versões e ambiente: {caminho_metadados}")


if __name__ == "__main__":
    main()
