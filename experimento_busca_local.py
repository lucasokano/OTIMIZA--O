"""Experimento reduzido de first improvement, sem reinícios do GRASP.

O padrão é sequencial. --processos permite execuções independentes em paralelo;
nesse caso os tempos de parede incluem a concorrência pelos recursos da máquina.
O prazo de cada execução começa imediatamente antes de sua construção.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from hashlib import sha256
import json
import platform
from shutil import copy2
from uuid import uuid4

import busca_local as modulo_busca
from pathlib import Path
import random
from statistics import mean, stdev
from time import perf_counter

from busca_local import calcular_custo, fazer_busca_local
from construcao import construir_arborescencia
from grafo import ler_grafo
from mochila import instalar_prensas
from registro_experimento import bloquear_experimento, carregar_execucoes, salvar_csv, salvar_execucao, salvar_json


def conferir_solucao(grafo, solucao):
    """Conferência independente após a medição, sem resolver a mochila."""
    pred = solucao["pred"]
    assert len(pred) == len(solucao["prensa"]) == grafo["n"] + 1
    assert pred[0] is None and not solucao["prensa"][0]
    assert pred[grafo["raiz"]] is None and not solucao["prensa"][grafo["raiz"]]
    gasto = 0
    for escritorio in range(1, grafo["n"] + 1):
        if escritorio == grafo["raiz"]:
            continue
        identificador = pred[escritorio]
        assert identificador is not None and 0 <= identificador < len(grafo["arcos"])
        arco = grafo["arcos"][identificador]
        assert arco["destino"] == escritorio
        if solucao["prensa"][escritorio]:
            gasto += arco["custo_instalacao"]
        visitados = set()
        atual = escritorio
        while atual != grafo["raiz"]:
            assert atual not in visitados
            visitados.add(atual)
            atual = grafo["arcos"][pred[atual]]["origem"]
    assert gasto <= grafo["orcamento"]
    return gasto


def executar_configuracao(configuracao):
    nome, grafo, alpha, semente, tempo_maximo = configuracao
    random.seed(semente)
    inicio = perf_counter()
    prazo_limite = inicio + tempo_maximo
    arborescencia_inicial = construir_arborescencia(grafo, alpha)
    tempo_construcao = perf_counter() - inicio
    inicio_mochila = perf_counter()
    arborescencia_com_prensas = instalar_prensas(grafo, arborescencia_inicial)
    tempo_mochila_inicial = perf_counter() - inicio_mochila
    custo_antes = calcular_custo(grafo, arborescencia_com_prensas)
    instante_inicial = perf_counter()
    estatisticas = {}
    solucao_final = fazer_busca_local(grafo, arborescencia_com_prensas, prazo_limite, estatisticas)
    tempo_total = perf_counter() - inicio
    gasto = conferir_solucao(grafo, solucao_final)
    custo_apos = calcular_custo(grafo, solucao_final)
    assert custo_apos == estatisticas["custo_final"] <= custo_antes
    reducao = custo_antes - custo_apos
    identificador = f"{nome}_alpha{alpha}_semente{semente}_tempo{tempo_maximo}"
    registro = {
        "id_execucao": identificador, "instancia": nome, "alpha": alpha,
        "semente": semente, "tempo_maximo": tempo_maximo,
        "custo_antes_busca": custo_antes, "custo_apos_busca": custo_apos,
        "reducao_absoluta": reducao,
        "reducao_percentual": 100 * reducao / custo_antes if custo_antes else None,
        "trocas_validas_avaliadas": estatisticas["trocas_validas_avaliadas"],
        "trocas_aceitas": estatisticas["trocas_aceitas"],
        "varreduras_iniciadas": estatisticas["varreduras_iniciadas"],
        "varreduras_completas": estatisticas["varreduras_completas"],
        "chamadas_mochila_busca": estatisticas["chamadas_mochila"],
        "tempo_mochila_busca_segundos": estatisticas["tempo_mochila_segundos"],
        "tempo_total_segundos": tempo_total,
        "tempo_busca_local_segundos": estatisticas["tempo_busca_local_segundos"],
        "tempo_construcao_segundos": tempo_construcao,
        "tempo_mochila_inicial_segundos": tempo_mochila_inicial,
        "excedente_prazo_segundos": max(0.0, tempo_total - tempo_maximo),
        "orcamento_utilizado": gasto, "solucao_valida": True,
        "motivo_encerramento": estatisticas["motivo_encerramento"],
    }
    historico = [{
        "id_execucao": identificador, "ordem": 0, "evento": "inicial",
        "tempo_desde_construcao_segundos": instante_inicial - inicio,
        "custo_anterior": None, "custo": custo_antes,
        "escritorio": None, "arco_removido": None, "arco_inserido": None,
    }]
    for ordem, melhoria in enumerate(estatisticas["melhorias"], start=1):
        historico.append({
            "id_execucao": identificador, "ordem": ordem, "evento": "melhoria",
            "tempo_desde_construcao_segundos": melhoria["instante"] - inicio,
            "custo_anterior": melhoria["custo_anterior"], "custo": melhoria["custo"],
            "escritorio": melhoria["escritorio"], "arco_removido": melhoria["arco_removido"],
            "arco_inserido": melhoria["arco_inserido"],
        })
    return registro, historico


def executar_configuracoes(configuracoes, processos):
    if processos == 1:
        for configuracao in configuracoes:
            yield executar_configuracao(configuracao)
    elif configuracoes:
        executor = ProcessPoolExecutor(max_workers=processos)
        try:
            futuros = [executor.submit(executar_configuracao, c) for c in configuracoes]
            for futuro in as_completed(futuros):
                yield futuro.result()
        finally:
            # Mantém o bloqueio até terminar as tarefas já iniciadas.
            executor.shutdown(wait=True, cancel_futures=True)


METRICAS = [
    "custo_antes_busca", "custo_apos_busca", "reducao_absoluta", "reducao_percentual",
    "trocas_validas_avaliadas", "trocas_aceitas", "varreduras_iniciadas",
    "varreduras_completas", "chamadas_mochila_busca", "tempo_mochila_busca_segundos",
    "tempo_total_segundos", "tempo_busca_local_segundos", "tempo_construcao_segundos",
    "tempo_mochila_inicial_segundos", "excedente_prazo_segundos", "orcamento_utilizado",
]


def exportar_resultados(pasta, execucoes, processos):
    campos = ["id_execucao", "instancia", "alpha", "semente", "tempo_maximo", "processos_experimento"] + METRICAS + ["solucao_valida", "motivo_encerramento"]
    campos_resumo = ["instancia", "alpha", "tempo_maximo", "processos_experimento", "execucoes", "encerramentos_tempo", "encerramentos_otimo_local"]
    for metrica in METRICAS:
        for estatistica in ("minimo", "maximo", "medio", "desvio_padrao_amostral"):
            campos_resumo.append(f"{metrica}_{estatistica}")
    campos_historico = ["id_execucao", "ordem", "evento", "tempo_desde_construcao_segundos", "custo_anterior", "custo", "escritorio", "arco_removido", "arco_inserido"]
    individuais, evolucao = [], []
    grupos = defaultdict(list)
    for registro, historico in sorted(execucoes.values(), key=lambda e: (e[0]["instancia"], e[0]["alpha"], e[0]["tempo_maximo"], e[0]["semente"])):
        individuais.append(registro)
        evolucao.extend(historico)
        grupos[(registro["instancia"], registro["alpha"], registro["tempo_maximo"])].append(registro)
    resumos = []
    for chave, grupo in sorted(grupos.items()):
        if len(grupo) != 3:
            continue  # Uma configuração só é consolidada com suas três sementes.
        resumo = {
            "instancia": chave[0], "alpha": chave[1], "tempo_maximo": chave[2],
            "processos_experimento": processos, "execucoes": 3,
            "encerramentos_tempo": sum(r["motivo_encerramento"] == "tempo" for r in grupo),
            "encerramentos_otimo_local": sum(r["motivo_encerramento"] == "otimo_local" for r in grupo),
        }
        for metrica in METRICAS:
            valores = [r[metrica] for r in grupo if r[metrica] is not None]
            resumo[f"{metrica}_minimo"] = min(valores) if valores else None
            resumo[f"{metrica}_maximo"] = max(valores) if valores else None
            resumo[f"{metrica}_medio"] = mean(valores) if valores else None
            resumo[f"{metrica}_desvio_padrao_amostral"] = stdev(valores) if len(valores) > 1 else (0 if valores else None)
        resumos.append(resumo)
    # Os CSVs são derivados dos checkpoints; uma retomada pode reconstruí-los.
    salvar_csv(pasta / "busca_local_individuais.csv", campos, individuais)
    salvar_csv(pasta / "busca_local_evolucao.csv", campos_historico, evolucao)
    salvar_csv(pasta / "busca_local_consolidados.csv", campos_resumo, resumos)


def preparar_lote(resultados, configuracoes, processos, retomar, novo):
    caminho_manifesto = resultados / "busca_local_lote_atual.json"
    pasta_codigo = Path(modulo_busca.__file__).resolve().parent
    nomes_codigo = ("grafo.py", "construcao.py", "mochila.py", "vizinhanca.py", "busca_local.py")
    assinatura_codigo = sha256(b"".join((pasta_codigo / nome).read_bytes() for nome in nomes_codigo)).hexdigest()
    grafos = {c[0]: sha256(json.dumps(c[1], sort_keys=True).encode("utf-8")).hexdigest() for c in configuracoes}
    parametros = {
        "processos": processos, "python": platform.python_version(),
        "assinatura_codigo": assinatura_codigo, "assinaturas_grafos": grafos,
        "configuracoes": [[c[0], c[2], c[3], c[4]] for c in configuracoes],
    }
    if retomar:
        if not caminho_manifesto.exists():
            raise ValueError("Não há checkpoints deste experimento para retomar. Use --novo para iniciar um lote.")
        with caminho_manifesto.open(encoding="utf-8") as arquivo:
            manifesto = json.load(arquivo)
        if manifesto["parametros"] != parametros:
            raise ValueError("Parâmetros, processos, código ou instâncias diferem do lote salvo. Não misturar resultados; use os mesmos parâmetros ou --novo.")
    else:
        csvs = [resultados / f"busca_local_{nome}.csv" for nome in ("individuais", "consolidados", "evolucao")]
        if (caminho_manifesto.exists() or any(p.exists() for p in csvs)) and not novo:
            raise ValueError("Já existem resultados. Use --retomar para continuar ou --novo para arquivar e começar novamente.")
        identificador = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ_") + uuid4().hex[:8]
        if caminho_manifesto.exists() or any(p.exists() for p in csvs):
            arquivo = resultados / "arquivo_busca_local" / identificador
            arquivo.mkdir(parents=True)
            for caminho in csvs + [caminho_manifesto]:
                if caminho.exists():
                    copy2(caminho, arquivo / caminho.name)
            (arquivo / "LEIA-ME.txt").write_text("Resultados anteriores arquivados antes de iniciar um lote novo. Não são usados nos CSVs atuais.\n", encoding="utf-8")
        manifesto = {
            "lote": identificador, "pasta_lote": f"execucoes_busca_local/{identificador}",
            "parametros": parametros, "situacao": "em_execucao", "concluidas": 0,
        }
        salvar_json(caminho_manifesto, manifesto)
    pasta_lote = resultados / manifesto["pasta_lote"]
    if pasta_lote.resolve().parent != (resultados / "execucoes_busca_local").resolve():
        raise ValueError("Pasta de checkpoints fora do diretório do experimento.")
    pasta_execucoes = pasta_lote / "execucoes"
    pasta_execucoes.mkdir(parents=True, exist_ok=True)
    salvar_json(pasta_lote / "metadados.json", manifesto)
    return manifesto, pasta_execucoes


def main():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--processos", type=int, choices=(1, 2, 4), default=1)
    modo = argumentos.add_mutually_exclusive_group()
    modo.add_argument("--retomar", action="store_true", help="Executar apenas configurações ainda sem checkpoint")
    modo.add_argument("--novo", action="store_true", help="Arquivar os CSVs anteriores e iniciar outro lote")
    opcoes = argumentos.parse_args()
    processos = opcoes.processos
    pasta = Path(__file__).resolve().parent
    resultados = pasta / "resultados"
    with bloquear_experimento(resultados):
        configuracoes = []
        for numero in range(1, 5):
            nome = f"ioad{numero:02d}"
            grafo = ler_grafo(pasta / "ioad" / f"{nome}.dat")
            for alpha in (0, 0.5):
                for semente in (0, 1, 2):
                    for tempo_maximo in (30, 60, 120):
                        configuracoes.append((nome, grafo, alpha, semente, tempo_maximo))
        manifesto, pasta_execucoes = preparar_lote(resultados, configuracoes, processos, opcoes.retomar, opcoes.novo)
        execucoes = carregar_execucoes(pasta_execucoes)
        por_id = {f"{c[0]}_alpha{c[2]}_semente{c[3]}_tempo{c[4]}": c for c in configuracoes}
        for identificador, (registro, _) in execucoes.items():
            if identificador not in por_id:
                raise ValueError(f"Checkpoint de configuração não solicitada: {identificador}.")
            c = por_id[identificador]
            if (registro["instancia"], registro["alpha"], registro["semente"], registro["tempo_maximo"], registro["processos_experimento"]) != (c[0], c[2], c[3], c[4], processos):
                raise ValueError(f"Parâmetros inconsistentes no checkpoint {identificador}.")
        pendentes = [c for identificador, c in por_id.items() if identificador not in execucoes]
        exportar_resultados(resultados, execucoes, processos)
        print(f"Lote {manifesto['lote']}: {len(execucoes)} concluídas; {len(pendentes)} pendentes; {processos} processo(s).", flush=True)
        print("Prazo global desde a construção. Uma avaliação iniciada pode concluir após o prazo.", flush=True)
        iterador = None
        try:
            iterador = executar_configuracoes(pendentes, processos) if pendentes else ()
            for registro, historico in iterador:
                registro["processos_experimento"] = processos
                salvar_execucao(pasta_execucoes, registro, historico)
                execucoes[registro["id_execucao"]] = (registro, historico)
                exportar_resultados(resultados, execucoes, processos)
                manifesto["concluidas"] = len(execucoes)
                salvar_json(resultados / "busca_local_lote_atual.json", manifesto)
                print(
                    f"{len(execucoes):02d}/72 {registro['instancia']} alpha={registro['alpha']} "
                    f"semente={registro['semente']} limite={registro['tempo_maximo']}: "
                    f"{registro['custo_antes_busca']} -> {registro['custo_apos_busca']}; "
                    f"{registro['trocas_aceitas']} aceitas; {registro['motivo_encerramento']}", flush=True,
                )
            if len(execucoes) != len(configuracoes):
                raise ValueError("O lote terminou com configurações pendentes; use --retomar.")
        except BaseException:
            manifesto["situacao"] = "interrompido"
            manifesto["concluidas"] = len(carregar_execucoes(pasta_execucoes))
            salvar_json(resultados / "busca_local_lote_atual.json", manifesto)
            salvar_json(pasta_execucoes.parent / "metadados.json", manifesto)
            raise
        finally:
            # Fecha o gerador ainda sob o bloqueio, mesmo se falhar a exportação.
            if pendentes and iterador is not None:
                iterador.close()
        manifesto["concluidas"] = len(execucoes)
        manifesto["situacao"] = "concluido"
        salvar_json(resultados / "busca_local_lote_atual.json", manifesto)
        salvar_json(pasta_execucoes.parent / "metadados.json", manifesto)
        print("CSVs reconstruídos de checkpoints completos: individuais, consolidados e evolução.")
        print("Para continuar: --retomar com o mesmo --processos. Para outro lote: --novo.")


if __name__ == "__main__":
    main()
