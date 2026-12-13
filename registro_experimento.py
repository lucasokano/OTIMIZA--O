"""Bloqueio da execução e gravação atômica dos resultados, usando apenas Python."""

from contextlib import contextmanager
import csv
import json
import os
from pathlib import Path
import tempfile


@contextmanager
def bloquear_experimento(pasta):
    """O sistema operacional libera o bloqueio quando o processo termina."""
    pasta.mkdir(parents=True, exist_ok=True)
    with (pasta / ".busca_local.lock").open("a+b") as arquivo:
        arquivo.seek(0, os.SEEK_END)
        if arquivo.tell() == 0:
            arquivo.write(b"0")
            arquivo.flush()
        arquivo.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(arquivo.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as erro:
                raise RuntimeError("Já existe um experimento de busca local ativo nesta pasta.") from erro
        else:
            import fcntl
            try:
                fcntl.flock(arquivo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as erro:
                raise RuntimeError("Já existe um experimento de busca local ativo nesta pasta.") from erro
        try:
            yield
        finally:
            arquivo.seek(0)
            if os.name == "nt":
                msvcrt.locking(arquivo.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(arquivo.fileno(), fcntl.LOCK_UN)


@contextmanager
def gravar_atomico(caminho):
    """Substitui o arquivo somente após terminar e sincronizar toda a escrita."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    descritor, nome_temporario = tempfile.mkstemp(
        prefix=f".{caminho.name}.", suffix=".tmp", dir=caminho.parent
    )
    temporario = Path(nome_temporario)
    try:
        with os.fdopen(descritor, "w", encoding="utf-8", newline="") as arquivo:
            yield arquivo
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(temporario, caminho)
    finally:
        if temporario.exists():
            temporario.unlink()


def salvar_json(caminho, dados):
    with gravar_atomico(caminho) as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2, allow_nan=False)
        arquivo.write("\n")


def salvar_csv(caminho, campos, registros):
    with gravar_atomico(caminho) as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(registros)


def conferir_execucao(registro, historico):
    identificador = registro["id_execucao"]
    if registro["solucao_valida"] is not True:
        raise ValueError(f"Solução não validada em {identificador}.")
    if registro["motivo_encerramento"] not in ("tempo", "otimo_local"):
        raise ValueError(f"Encerramento inválido em {identificador}.")
    if len(historico) != registro["trocas_aceitas"] + 1:
        raise ValueError(f"Histórico incompleto em {identificador}.")
    if registro["trocas_validas_avaliadas"] != registro["chamadas_mochila_busca"]:
        raise ValueError(f"Contadores inconsistentes em {identificador}.")
    if not historico or historico[0]["evento"] != "inicial":
        raise ValueError(f"Histórico sem estado inicial em {identificador}.")
    if historico[0]["custo"] != registro["custo_antes_busca"] or historico[-1]["custo"] != registro["custo_apos_busca"]:
        raise ValueError(f"Custos inconsistentes em {identificador}.")
    for ordem, evento in enumerate(historico):
        if evento["id_execucao"] != identificador or evento["ordem"] != ordem:
            raise ValueError(f"Identificação ou ordem inválida em {identificador}.")
        if not 0 <= evento["tempo_desde_construcao_segundos"] <= registro["tempo_total_segundos"]:
            raise ValueError(f"Tempo inválido no histórico de {identificador}.")
        if ordem:
            anterior = historico[ordem - 1]
            if evento["evento"] != "melhoria" or evento["custo_anterior"] != anterior["custo"] or evento["custo"] >= anterior["custo"]:
                raise ValueError(f"Melhoria inconsistente em {identificador}.")
            if evento["tempo_desde_construcao_segundos"] < anterior["tempo_desde_construcao_segundos"]:
                raise ValueError(f"Histórico fora de ordem em {identificador}.")


def salvar_execucao(pasta, registro, historico):
    conferir_execucao(registro, historico)
    caminho = pasta / f"{registro['id_execucao']}.json"
    if caminho.exists():
        raise ValueError(f"Execução já registrada: {registro['id_execucao']}.")
    # Registro e histórico são publicados juntos, nunca em dois arquivos separados.
    salvar_json(caminho, {"registro": registro, "historico": historico})


def carregar_execucoes(pasta):
    execucoes = {}
    for caminho in sorted(pasta.glob("*.json")):
        with caminho.open(encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        registro, historico = dados["registro"], dados["historico"]
        identificador = registro["id_execucao"]
        if caminho.stem != identificador or identificador in execucoes:
            raise ValueError(f"Checkpoint duplicado ou com nome incorreto: {caminho}.")
        conferir_execucao(registro, historico)
        execucoes[identificador] = (registro, historico)
    return execucoes
