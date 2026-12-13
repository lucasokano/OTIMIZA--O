"""Testes da primeira melhoria, prazo global, estatísticas e experimento reduzido."""

from copy import deepcopy
import csv
from io import StringIO
from pathlib import Path
from statistics import mean, stdev
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from busca_local import avaliar_troca, calcular_custo, fazer_busca_local
import experimento_busca_local
import main as programa
from mochila import instalar_prensas
from teste_busca_local import calcular_custo_e_orcamento
from teste_vizinhanca import alcanca_todos, criar_grafo
from vizinhanca import gerar_vizinhanca


class Relogio:
    def __init__(self, tempo=0):
        self.tempo = tempo

    def __call__(self):
        return self.tempo


def criar_exemplo():
    grafo = criar_grafo(3, [(1, 2), (1, 3)] + [(2, 3)] * 5)
    grafo["orcamento"] = 1
    custos = [(10, 4, 1), (20, 10, 1), (15, 3, 1), (25, 15, 1),
              (16, 10, 1), (21, 0, 1), (12, 0, 2)]
    for arco, (normal, prensa, instalacao) in zip(grafo["arcos"], custos):
        arco.update(custo_normal=normal, custo_prensa=prensa, custo_instalacao=instalacao)
    arvore = instalar_prensas(grafo, {"pred": [None, None, 0, 1], "prensa": [False] * 4})
    return grafo, arvore


class TestePrimeiraMelhoria(unittest.TestCase):
    def setUp(self):
        self.grafo, self.arvore = criar_exemplo()

    def test_primeira_melhoria_reinicio_e_soma_reaproveitada(self):
        dados = {}
        with (
            patch("busca_local.perf_counter", return_value=0),
            patch("busca_local.avaliar_troca", wraps=avaliar_troca) as avaliar,
            patch("busca_local.gerar_vizinhanca", wraps=gerar_vizinhanca) as gerar,
        ):
            resultado = fazer_busca_local(self.grafo, self.arvore, 10, dados)
        self.assertEqual([m["custo"] for m in dados["melhorias"]], [13, 10])
        # Aceita 13 antes de examinar a candidata de custo 10 que aparece depois.
        self.assertEqual(avaliar.call_args_list[0].args[2], (3, 2))
        # Após aceitar o arco 2, recomeça pelo arco 1, não continua pelo arco 3.
        self.assertEqual(avaliar.call_args_list[1].args[2], (3, 1))
        self.assertEqual([c.args[3] for c in avaliar.call_args_list], [30] + [25] * 4 + [31] * 5)
        self.assertEqual(gerar.call_count, 3)
        self.assertEqual([c.args[1]["pred"][3] for c in gerar.call_args_list], [1, 2, 5])
        self.assertEqual(dados["trocas_aceitas"], 2)
        self.assertEqual(dados["trocas_validas_avaliadas"], 10)
        self.assertEqual(dados["chamadas_mochila"], 10)
        self.assertEqual(dados["varreduras_completas"], 1)
        self.assertEqual(dados["motivo_encerramento"], "otimo_local")
        self.assertEqual(calcular_custo(self.grafo, resultado), 10)
        for troca in gerar_vizinhanca(self.grafo, resultado)["trocas_validas"]:
            _, custo = avaliar_troca(self.grafo, resultado, troca)
            self.assertGreaterEqual(custo, 10)

    def test_rejeita_custos_iguais_ou_maiores(self):
        self.grafo["arcos"].append(self.grafo["arcos"][5].copy())
        self.grafo["m"] += 1
        self.grafo["entrada"][3].append(7)
        self.grafo["saida"][2].append(7)
        otima = instalar_prensas(self.grafo, {"pred": [None, None, 0, 5], "prensa": [False] * 4})
        original = deepcopy(otima)
        dados = {}
        with patch("busca_local.perf_counter", return_value=0):
            resultado = fazer_busca_local(self.grafo, otima, 10, dados)
        self.assertEqual(resultado, original)
        self.assertEqual(otima, original)
        self.assertEqual(dados["trocas_aceitas"], 0)
        self.assertEqual(dados["trocas_validas_avaliadas"], 6)
        self.assertEqual(dados["motivo_encerramento"], "otimo_local")

    def test_preservacao_viabilidade_orcamento_e_melhorias_estritas(self):
        original = deepcopy(self.arvore)
        grafo_original = deepcopy(self.grafo)
        dados = {}
        with patch("busca_local.perf_counter", return_value=0):
            resultado = fazer_busca_local(self.grafo, self.arvore, 10, dados)
        self.assertEqual(self.arvore, original)
        self.assertEqual(self.grafo, grafo_original)
        self.assertIsNot(resultado["pred"], self.arvore["pred"])
        self.assertIsNot(resultado["prensa"], self.arvore["prensa"])
        self.assertTrue(alcanca_todos(self.grafo, resultado["pred"]))
        custo, gasto = calcular_custo_e_orcamento(self.grafo, resultado)
        self.assertLessEqual(gasto, self.grafo["orcamento"])
        self.assertEqual(custo, dados["custo_final"])
        for melhoria in dados["melhorias"]:
            self.assertLess(melhoria["custo"], melhoria["custo_anterior"])

    def test_prazo_ja_esgotado_nao_inicia_avaliacao(self):
        dados = {}
        with (
            patch("busca_local.perf_counter", return_value=10),
            patch("busca_local.gerar_vizinhanca", side_effect=AssertionError("Não iniciar varredura")),
            patch("busca_local.avaliar_troca", side_effect=AssertionError("Não avaliar")),
        ):
            resultado = fazer_busca_local(self.grafo, self.arvore, 10, dados)
        self.assertEqual(resultado, self.arvore)
        self.assertEqual(dados["trocas_validas_avaliadas"], 0)
        self.assertEqual(dados["motivo_encerramento"], "tempo")

    def test_melhor_solucao_preservada_apos_avaliacao_que_excede_prazo(self):
        relogio = Relogio()
        dados = {}

        def avaliar_lentamente(*argumentos):
            resultado = avaliar_troca(*argumentos)
            relogio.tempo = 2
            return resultado

        with (
            patch("busca_local.perf_counter", side_effect=relogio),
            patch("busca_local.avaliar_troca", side_effect=avaliar_lentamente) as avaliar,
        ):
            resultado = fazer_busca_local(self.grafo, self.arvore, 1, dados)
        self.assertEqual(avaliar.call_count, 1)
        self.assertEqual(dados["trocas_aceitas"], 1)
        self.assertEqual(dados["motivo_encerramento"], "tempo")
        self.assertEqual(dados["excedente_prazo_segundos"], 1)
        self.assertEqual(calcular_custo(self.grafo, resultado), 13)
        self.assertEqual(dados["melhorias"][0]["instante"], 2)
        self.assertEqual(calcular_custo(self.grafo, self.arvore), 20)

    def test_tempo_esgota_apos_rejeicao_sem_perder_solucao(self):
        relogio = Relogio()
        dados = {}
        otima = instalar_prensas(self.grafo, {"pred": [None, None, 0, 5], "prensa": [False] * 4})

        def avaliar_lentamente(*argumentos):
            resultado = avaliar_troca(*argumentos)
            relogio.tempo = 2
            return resultado

        with (
            patch("busca_local.perf_counter", side_effect=relogio),
            patch("busca_local.avaliar_troca", side_effect=avaliar_lentamente) as avaliar,
        ):
            resultado = fazer_busca_local(self.grafo, otima, 1, dados)
        self.assertEqual(avaliar.call_count, 1)
        self.assertEqual(resultado, otima)
        self.assertEqual(dados["trocas_aceitas"], 0)
        self.assertEqual(dados["varreduras_completas"], 0)
        self.assertEqual(dados["motivo_encerramento"], "tempo")

    def test_tempo_verificado_apos_gerar_vizinhanca(self):
        relogio = Relogio()
        dados = {}

        def gerar_lentamente(*argumentos):
            resultado = gerar_vizinhanca(*argumentos)
            relogio.tempo = 2
            return resultado

        with (
            patch("busca_local.perf_counter", side_effect=relogio),
            patch("busca_local.gerar_vizinhanca", side_effect=gerar_lentamente),
            patch("busca_local.avaliar_troca", side_effect=AssertionError("Não iniciar após o prazo")),
        ):
            resultado = fazer_busca_local(self.grafo, self.arvore, 1, dados)
        self.assertEqual(resultado, self.arvore)
        self.assertEqual(dados["trocas_validas_avaliadas"], 0)
        self.assertEqual(dados["motivo_encerramento"], "tempo")

    def test_instrumentacao_mede_somente_a_chamada_da_mochila(self):
        dados = {}
        with patch("busca_local.perf_counter", side_effect=[10, 12]):
            avaliar_troca(self.grafo, self.arvore, (3, 2), estatisticas=dados)
        self.assertEqual(dados["tempo_mochila_segundos"], 2)
        self.assertEqual(dados["chamadas_mochila"], 1)


class TestePrazoGlobalMain(unittest.TestCase):
    def test_prazo_contado_antes_da_construcao(self):
        grafo, arvore = criar_exemplo()
        relogio = Relogio(100)

        def construir(*argumentos):
            relogio.tempo += 5
            return {"pred": arvore["pred"].copy(), "prensa": [False] * 4}

        def instalar(*argumentos):
            relogio.tempo += 3
            return deepcopy(arvore)

        with (
            patch("sys.argv", ["main.py", "artificial.dat", "--tempo-maximo", "6"]),
            patch("sys.stdout", new_callable=StringIO),
            patch.object(programa, "ler_grafo", return_value=grafo),
            patch.object(programa, "construir_arborescencia", side_effect=construir),
            patch.object(programa, "instalar_prensas", side_effect=instalar),
            patch.object(programa, "perf_counter", side_effect=relogio),
            patch("busca_local.perf_counter", side_effect=relogio),
            patch.object(programa, "fazer_busca_local", wraps=fazer_busca_local) as buscar,
            patch("busca_local.avaliar_troca", side_effect=AssertionError("Prazo global já esgotado")),
        ):
            programa.main()
        self.assertEqual(buscar.call_args.args[2], 106)
        self.assertEqual(buscar.call_args.kwargs["estatisticas"]["motivo_encerramento"], "tempo")

    def test_limite_padrao_trinta_segundos(self):
        grafo, _ = criar_exemplo()
        with (
            patch("sys.argv", ["main.py", "artificial.dat"]),
            patch("sys.stdout", new_callable=StringIO),
            patch.object(programa, "ler_grafo", return_value=grafo),
            patch.object(programa, "perf_counter", return_value=100),
            patch("busca_local.perf_counter", return_value=100),
            patch.object(programa, "fazer_busca_local", wraps=fazer_busca_local) as buscar,
        ):
            programa.main()
        self.assertEqual(buscar.call_args.args[2], 130)


class TesteExperimentoBuscaLocal(unittest.TestCase):
    def test_execucoes_independentes_em_processos(self):
        grafo, _ = criar_exemplo()
        configuracoes = [("artificial", grafo, 0, semente, 30) for semente in (0, 1)]
        resultados = list(experimento_busca_local.executar_configuracoes(configuracoes, 2))
        self.assertEqual(len(resultados), 2)
        self.assertEqual({registro["semente"] for registro, _ in resultados}, {0, 1})
        for registro, historico in resultados:
            self.assertEqual(registro["motivo_encerramento"], "otimo_local")
            self.assertTrue(registro["solucao_valida"])
            self.assertEqual(int(historico[-1]["custo"]), registro["custo_apos_busca"])

    def test_instancia_de_custo_zero(self):
        grafo = criar_grafo(1, [])
        registro, historico = experimento_busca_local.executar_configuracao(("artificial", grafo, 0, 0, 30))
        self.assertIsNone(registro["reducao_percentual"])
        self.assertEqual(registro["custo_apos_busca"], 0)
        self.assertEqual(registro["motivo_encerramento"], "otimo_local")
        self.assertEqual(len(historico), 1)

    def test_csvs_e_historico_com_instancias_artificiais(self):
        grafo, _ = criar_exemplo()
        with TemporaryDirectory() as pasta:
            with (
                patch("sys.argv", ["experimento_busca_local.py"]),
                patch("sys.stdout", new_callable=StringIO),
                patch.object(experimento_busca_local, "__file__", str(Path(pasta) / "experimento_busca_local.py")),
                patch.object(experimento_busca_local, "ler_grafo", return_value=grafo) as ler,
            ):
                experimento_busca_local.main()
            self.assertEqual(ler.call_count, 4)
            resultados = Path(pasta) / "resultados"
            def carregar(nome):
                with (resultados / nome).open(encoding="utf-8", newline="") as arquivo:
                    return list(csv.DictReader(arquivo))
            individuais = carregar("busca_local_individuais.csv")
            consolidados = carregar("busca_local_consolidados.csv")
            historico = carregar("busca_local_evolucao.csv")
        self.assertEqual(len(individuais), 72)
        self.assertEqual(len(consolidados), 24)
        self.assertEqual(len({r["id_execucao"] for r in individuais}), 72)
        for registro in individuais:
            evolucao = [r for r in historico if r["id_execucao"] == registro["id_execucao"]]
            self.assertEqual(len(evolucao), int(registro["trocas_aceitas"]) + 1)
            self.assertEqual(evolucao[0]["evento"], "inicial")
            self.assertEqual(int(evolucao[0]["custo"]), int(registro["custo_antes_busca"]))
            self.assertEqual(int(evolucao[-1]["custo"]), int(registro["custo_apos_busca"]))
            for anterior, atual in zip(evolucao, evolucao[1:]):
                self.assertEqual(int(atual["custo_anterior"]), int(anterior["custo"]))
                self.assertLess(int(atual["custo"]), int(anterior["custo"]))
                self.assertGreaterEqual(float(atual["tempo_desde_construcao_segundos"]), float(anterior["tempo_desde_construcao_segundos"]))
            self.assertEqual(registro["solucao_valida"], "True")
            self.assertEqual(registro["processos_experimento"], "1")
        for resumo in consolidados:
            grupo = [r for r in individuais if (r["instancia"], r["alpha"], r["tempo_maximo"]) == (resumo["instancia"], resumo["alpha"], resumo["tempo_maximo"])]
            self.assertEqual(sorted(int(r["semente"]) for r in grupo), [0, 1, 2])
            for campo in resumo:
                if campo.endswith("_medio"):
                    metrica = campo.removesuffix("_medio")
                    valores = [float(r[metrica]) for r in grupo]
                    self.assertAlmostEqual(float(resumo[campo]), mean(valores))
                    self.assertAlmostEqual(float(resumo[f"{metrica}_minimo"]), min(valores))
                    self.assertAlmostEqual(float(resumo[f"{metrica}_maximo"]), max(valores))
                    self.assertAlmostEqual(float(resumo[f"{metrica}_desvio_padrao_amostral"]), stdev(valores))


if __name__ == "__main__":
    unittest.main(verbosity=2)
