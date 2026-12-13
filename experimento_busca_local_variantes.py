"""48 execuções sequenciais de 30 s, com checkpoints e retomada segura."""

import argparse
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
import random
from statistics import mean, stdev
from time import perf_counter

from busca_local import calcular_custo
from busca_local_variantes import fazer_busca_local_exata, fazer_busca_local_hibrida
from construcao import construir_arborescencia
from experimento_busca_local import conferir_solucao
from grafo import ler_grafo
from mochila_numba import instalar_prensas
from registro_experimento import bloquear_experimento, salvar_csv, salvar_json


METRICAS = [
    "custo_inicial_exato", "custo_final_exato", "melhoria_percentual",
    "trocas_validas_avaliadas", "trocas_aceitas", "varreduras_completas",
    "tempo_total_segundos", "tempo_mochila_busca_segundos",
    "tempo_exato_inicial_segundos", "tempo_finalizacao_exata_segundos",
    "reserva_finalizacao_segundos", "excedente_prazo_segundos", "orcamento_utilizado",
]


def assinatura(dados):
    return sha256(json.dumps(dados, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()


def aquecer_numba():
    grafo = {"n": 2, "raiz": 1, "orcamento": 1, "arcos": [
        {"destino": 2, "custo_normal": 2, "custo_prensa": 1, "custo_instalacao": 1}]}
    inicio = perf_counter()
    instalar_prensas(grafo, {"pred": [None, None, 0], "prensa": [False] * 3})
    return perf_counter() - inicio


def identificar(nome, alpha, semente, variante):
    return f"{nome}_alpha{alpha}_semente{semente}_{variante}"


def executar_variante(nome, grafo, arvore, alpha, semente, variante):
    original = deepcopy(arvore)
    estatisticas = {}
    inicio = perf_counter()
    funcao = fazer_busca_local_exata if variante == "exata" else fazer_busca_local_hibrida
    final = funcao(grafo, arvore, inicio + 30.0, estatisticas)
    tempo_total = perf_counter() - inicio
    # Conferência fora do tempo, sem resolver novamente a mochila.
    gasto = conferir_solucao(grafo, final)
    if arvore != original:
        raise ValueError("A arborescência original foi alterada.")
    custo_final = calcular_custo(grafo, final)
    custo_inicial = estatisticas["custo_inicial_exato"]
    if custo_final != estatisticas["custo_final_exato"] or custo_final > custo_inicial:
        raise ValueError("Solução final pior que a referência exata inicial.")
    registro = {
        "id_execucao": identificar(nome, alpha, semente, variante),
        "instancia": nome, "alpha": alpha, "semente": semente, "variante": variante,
        "tempo_maximo": 30.0, "assinatura_arvore_inicial": assinatura(arvore["pred"]),
        "custo_inicial_exato": custo_inicial, "custo_final_exato": custo_final,
        "melhoria_percentual": 100 * (custo_inicial - custo_final) / custo_inicial if custo_inicial else None,
        "trocas_validas_avaliadas": estatisticas["trocas_validas_avaliadas"],
        "trocas_aceitas": estatisticas["trocas_aceitas"],
        "varreduras_completas": estatisticas["varreduras_completas"],
        "tempo_total_segundos": tempo_total,
        "tempo_mochila_busca_segundos": estatisticas["tempo_mochila_segundos"],
        "tempo_exato_inicial_segundos": estatisticas["tempo_exato_inicial_segundos"],
        "tempo_finalizacao_exata_segundos": estatisticas["tempo_finalizacao_exata_segundos"],
        "reserva_finalizacao_segundos": estatisticas["reserva_finalizacao_segundos"],
        "excedente_prazo_segundos": max(0.0, tempo_total - 30.0),
        "orcamento_utilizado": gasto, "retornou_inicial_exata": estatisticas["retornou_inicial_exata"],
        "motivo_encerramento": estatisticas["motivo_encerramento"],
        "otimo_local_avaliador": estatisticas["otimo_local_avaliador"],
    }
    return {"registro": registro, "estatisticas": estatisticas, "solucao": final}


def exportar_resultados(pasta, execucoes):
    registros = [dados["registro"] for _, dados in sorted(execucoes.items())]
    if not registros:
        return
    salvar_csv(pasta / "variantes_busca_local_individuais.csv", list(registros[0]), registros)
    grupos = defaultdict(list)
    for registro in registros:
        grupos[(registro["instancia"], registro["alpha"], registro["variante"])].append(registro)
    resumos = []
    for (nome, alpha, variante), grupo in sorted(grupos.items()):
        if len(grupo) != 3:
            continue
        resumo = {"instancia": nome, "alpha": alpha, "variante": variante, "execucoes": 3,
                  "encerramentos_tempo": sum(r["motivo_encerramento"] == "tempo" for r in grupo),
                  "encerramentos_otimo_local": sum(r["motivo_encerramento"] == "otimo_local" for r in grupo),
                  "retornos_inicial_exata": sum(r["retornou_inicial_exata"] for r in grupo)}
        for metrica in METRICAS:
            valores = [r[metrica] for r in grupo if r[metrica] is not None]
            for sufixo, funcao in (("minimo", min), ("maximo", max), ("medio", mean)):
                resumo[f"{metrica}_{sufixo}"] = funcao(valores) if valores else None
            resumo[f"{metrica}_desvio_padrao_amostral"] = stdev(valores) if len(valores) > 1 else None
        resumos.append(resumo)
    campos = list(resumos[0]) if resumos else ["instancia", "alpha", "variante", "execucoes"]
    salvar_csv(pasta / "variantes_busca_local_consolidados.csv", campos, resumos)


def conferir_checkpoint(dados, grafo, arvore, configuracao):
    registro, estatisticas = dados["registro"], dados["estatisticas"]
    nome, alpha, semente, variante = configuracao
    esperado = identificar(*configuracao)
    if (registro["id_execucao"], registro["instancia"], registro["alpha"],
        registro["semente"], registro["variante"], registro["tempo_maximo"]) != (
            esperado, nome, alpha, semente, variante, 30.0):
        raise ValueError("Configuração incompatível no checkpoint.")
    if registro["assinatura_arvore_inicial"] != assinatura(arvore["pred"]):
        raise ValueError("Árvore inicial diferente no checkpoint.")
    gasto = conferir_solucao(grafo, dados["solucao"])
    if (calcular_custo(grafo, dados["solucao"]) != registro["custo_final_exato"]
        or registro["custo_final_exato"] > registro["custo_inicial_exato"]
        or gasto != registro["orcamento_utilizado"]
        or registro["motivo_encerramento"] not in ("tempo", "otimo_local")
        or registro["trocas_aceitas"] != len(estatisticas["melhorias"])
        or registro["trocas_validas_avaliadas"] != estatisticas["chamadas_mochila"]):
        raise ValueError("Checkpoint inconsistente.")


def preparar_lote(pasta, parametros, retomar):
    caminho = pasta / "variantes_busca_local_lote.json"
    checkpoints = pasta / "execucoes_variantes_busca_local"
    if retomar:
        if not caminho.exists():
            raise ValueError("Não existe lote para retomar.")
        manifesto = json.loads(caminho.read_text(encoding="utf-8"))
        if manifesto["parametros"] != parametros:
            raise ValueError("Código, dependências, parâmetros ou instâncias diferentes do lote salvo.")
    else:
        if caminho.exists() or checkpoints.exists() or any(pasta.glob("variantes_busca_local_*.csv")):
            raise ValueError("Lote existente: use --retomar ou --resultados com outra pasta.")
        manifesto = {"parametros": parametros, "concluidas": 0, "situacao": "em_execucao"}
        salvar_json(caminho, manifesto)
    checkpoints.mkdir(exist_ok=True)
    return manifesto, checkpoints


def main():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--retomar", action="store_true")
    argumentos.add_argument("--resultados", type=Path, default=Path(__file__).resolve().parent / "resultados")
    opcoes = argumentos.parse_args()
    pasta = opcoes.resultados
    codigo = Path(__file__).resolve().parent
    with bloquear_experimento(pasta):
        grafos = {f"ioad{i:02d}": ler_grafo(codigo / "ioad" / f"ioad{i:02d}.dat") for i in range(1, 5)}
        configuracoes = [(nome, alpha, semente, variante) for nome in grafos
                         for alpha in (0, 0.5) for semente in (0, 1, 2) for variante in ("exata", "hibrida")]
        fontes = ("grafo.py", "construcao.py", "vizinhanca.py", "busca_local.py", "busca_local_variantes.py",
                  "mochila_numba.py", "mochila_gulosa.py", "registro_experimento.py",
                  "experimento_busca_local.py", "experimento_busca_local_variantes.py")
        parametros = {
            "configuracoes": [list(c) for c in configuracoes], "tempo_maximo": 30.0,
            "python": platform.python_version(), "dependencias": {n: version(n) for n in ("numpy", "numba", "llvmlite")},
            "sistema": platform.platform(), "processador": platform.processor(),
            "fontes_sha256": {n: sha256((codigo / n).read_bytes()).hexdigest() for n in fontes},
            "grafos_sha256": {n: assinatura(g) for n, g in grafos.items()},
        }
        manifesto, checkpoints = preparar_lote(pasta, parametros, opcoes.retomar)
        execucoes = {}
        aquecimento = aquecer_numba()
        print(f"Numba aquecido fora das medições: {aquecimento:.6f} s. Execução sequencial.", flush=True)
        esperados = {identificar(*c) for c in configuracoes}
        if any(p.stem not in esperados for p in checkpoints.glob("*.json")):
            raise ValueError("Checkpoint de configuração desconhecida.")
        # Uma árvore por par (instância, alpha, semente), inclusive na retomada.
        arvores = {}
        for nome, alpha, semente, _ in configuracoes:
            chave = nome, alpha, semente
            if chave not in arvores:
                random.seed(semente)
                arvores[chave] = construir_arborescencia(grafos[nome], alpha)
        for configuracao in configuracoes:
            identificador = identificar(*configuracao)
            caminho = checkpoints / f"{identificador}.json"
            if caminho.exists():
                pacote = json.loads(caminho.read_text(encoding="utf-8"))
                dados = pacote["dados"]
                if assinatura(dados) != pacote["sha256"]:
                    raise ValueError("Checksum inválido no checkpoint.")
                conferir_checkpoint(dados, grafos[configuracao[0]], arvores[configuracao[:3]], configuracao)
                execucoes[identificador] = dados
        exportar_resultados(pasta, execucoes)
        print(f"{len(execucoes)}/48 já concluídas. Prazo inclui avaliação inicial e finalização exata.", flush=True)
        try:
            for configuracao in configuracoes:
                identificador = identificar(*configuracao)
                if identificador in execucoes:
                    continue
                nome, alpha, semente, variante = configuracao
                dados = executar_variante(nome, grafos[nome], arvores[configuracao[:3]], alpha, semente, variante)
                conferir_checkpoint(dados, grafos[nome], arvores[configuracao[:3]], configuracao)
                caminho = checkpoints / f"{identificador}.json"
                if caminho.exists():
                    raise ValueError("Checkpoint já existente; não sobrescrever.")
                salvar_json(caminho, {"dados": dados, "sha256": assinatura(dados)})
                execucoes[identificador] = dados
                exportar_resultados(pasta, execucoes)
                manifesto.update(concluidas=len(execucoes), situacao="em_execucao")
                salvar_json(pasta / "variantes_busca_local_lote.json", manifesto)
                r = dados["registro"]
                print(f"{len(execucoes):02d}/48 {identificador}: {r['custo_inicial_exato']} -> {r['custo_final_exato']}; {r['motivo_encerramento']}", flush=True)
        except BaseException:
            manifesto.update(concluidas=len(list(checkpoints.glob("*.json"))), situacao="interrompido")
            salvar_json(pasta / "variantes_busca_local_lote.json", manifesto)
            raise
        manifesto.update(concluidas=len(execucoes), situacao="concluido")
        salvar_json(pasta / "variantes_busca_local_lote.json", manifesto)
        print("Experimento concluído; CSVs individuais e consolidados gerados.")


if __name__ == "__main__":
    main()
