"""Variantes Numba e híbrida, usando o mesmo first improvement original."""

from time import perf_counter

from busca_local import calcular_custo, fazer_busca_local
from mochila_gulosa import instalar_prensas_gulosa
from mochila_numba import instalar_prensas as instalar_prensas_numba


def fazer_busca_local_exata(grafo, arborescencia, prazo_limite, estatisticas=None):
    return _fazer_variante(grafo, arborescencia, prazo_limite, "exata", estatisticas)


def fazer_busca_local_hibrida(grafo, arborescencia, prazo_limite, estatisticas=None):
    return _fazer_variante(grafo, arborescencia, prazo_limite, "hibrida", estatisticas)


def _fazer_variante(grafo, arborescencia, prazo_limite, variante, estatisticas):
    """Prazo absoluto de perf_counter, incluindo instalações inicial e final.

    A parada é cooperativa: uma mochila iniciada pode terminar após o prazo.
    A híbrida reserva duas vezes o tempo exato inicial (mínimo 10 ms) para
    finalizar. Essa reserva é uma estimativa, não um limite rígido de duração.
    """
    inicio = perf_counter()
    inicio_exato = perf_counter()
    inicial_exata = instalar_prensas_numba(grafo, arborescencia)
    tempo_exato_inicial = perf_counter() - inicio_exato
    custo_inicial_exato = calcular_custo(grafo, inicial_exata)
    reserva = max(0.01, 2 * tempo_exato_inicial) if variante == "hibrida" else 0.0
    instalador = instalar_prensas_numba if variante == "exata" else instalar_prensas_gulosa
    inicial = inicial_exata if variante == "exata" else instalar_prensas_gulosa(grafo, arborescencia)
    dados_busca = {}
    encontrada = fazer_busca_local(
        grafo, inicial, prazo_limite - reserva, dados_busca, instalador=instalador
    )
    tempo_finalizacao = 0.0
    if variante == "hibrida":
        inicio_finalizacao = perf_counter()
        encontrada = instalar_prensas_numba(grafo, encontrada)
        tempo_finalizacao = perf_counter() - inicio_finalizacao
    custo_encontrado = calcular_custo(grafo, encontrada)
    # Uma melhoria gulosa não implica melhoria em relação ao ótimo inicial.
    retorno_inicial = custo_encontrado > custo_inicial_exato
    final = inicial_exata if retorno_inicial else encontrada
    custo_final = min(custo_encontrado, custo_inicial_exato)
    fim = perf_counter()
    if estatisticas is not None:
        estatisticas.update(dados_busca)
        estatisticas.update({
            "variante": variante, "custo_inicial_busca": dados_busca["custo_inicial"],
            "custo_final_busca": dados_busca["custo_final"],
            "custo_inicial": custo_inicial_exato, "custo_final": custo_final,
            "custo_inicial_exato": custo_inicial_exato, "custo_final_exato": custo_final,
            "retornou_inicial_exata": retorno_inicial,
            "tempo_exato_inicial_segundos": tempo_exato_inicial,
            "tempo_finalizacao_exata_segundos": tempo_finalizacao,
            "reserva_finalizacao_segundos": reserva,
            "tempo_total_segundos": fim - inicio,
            "excedente_prazo_segundos": max(0.0, fim - prazo_limite),
            "otimo_local_avaliador": "exato" if variante == "exata" else "guloso",
        })
    return final
