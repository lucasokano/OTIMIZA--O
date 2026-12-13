"""Testes da avaliação isolada de trocas, com enumeração independente de prensas."""

from copy import deepcopy
from itertools import product
from pathlib import Path
import random
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from busca_local import avaliar_troca
from construcao import construir_arborescencia
from grafo import ler_grafo
from mochila import instalar_prensas
from teste_vizinhanca import alcanca_todos, criar_grafo
from vizinhanca import gerar_vizinhanca


def somar_custos_normais(grafo, solucao):
    return sum(grafo["arcos"][i]["custo_normal"] for i in solucao["pred"] if i is not None)


def calcular_custo_e_orcamento(grafo, solucao):
    custo = 0
    orcamento = 0
    for escritorio, identificador in enumerate(solucao["pred"]):
        if identificador is None:
            continue
        arco = grafo["arcos"][identificador]
        if solucao["prensa"][escritorio]:
            custo += arco["custo_prensa"]
            orcamento += arco["custo_instalacao"]
        else:
            custo += arco["custo_normal"]
    return custo, orcamento


def enumerar_custo_otimo(grafo, solucao):
    arcos = [grafo["arcos"][i] for i in solucao["pred"] if i is not None]
    melhor = None
    for combinacao in product((False, True), repeat=len(arcos)):
        gasto = sum(a["custo_instalacao"] for a, usa in zip(arcos, combinacao) if usa)
        if gasto <= grafo["orcamento"]:
            custo = sum(a["custo_prensa"] if usa else a["custo_normal"] for a, usa in zip(arcos, combinacao))
            melhor = custo if melhor is None else min(melhor, custo)
    return melhor


class TesteEtapasIniciais(unittest.TestCase):
    def test_leitura_das_doze_instancias_e_adjacencias(self):
        pasta = Path(__file__).resolve().parent / "ioad"
        for numero in range(1, 13):
            with self.subTest(instancia=numero):
                grafo = ler_grafo(pasta / f"ioad{numero:02d}.dat")
                self.assertEqual(len(grafo["arcos"]), grafo["m"])
                self.assertEqual(len(grafo["entrada"]), grafo["n"] + 1)
                self.assertEqual(len(grafo["saida"]), grafo["n"] + 1)
                self.assertEqual(grafo["entrada"][0], [])
                self.assertEqual(grafo["saida"][0], [])
                entradas = []
                saidas = []
                for escritorio in range(1, grafo["n"] + 1):
                    for identificador in grafo["entrada"][escritorio]:
                        self.assertEqual(grafo["arcos"][identificador]["destino"], escritorio)
                        entradas.append(identificador)
                    for identificador in grafo["saida"][escritorio]:
                        self.assertEqual(grafo["arcos"][identificador]["origem"], escritorio)
                        saidas.append(identificador)
                self.assertEqual(sorted(entradas), list(range(grafo["m"])))
                self.assertEqual(sorted(saidas), list(range(grafo["m"])))

    def test_leitura_rejeita_arquivos_invalidos(self):
        casos = [
            "2 2 1 10\n1 2 5 3 2\n", "2 0 3 10\n",
            "2 1 1 10\n0 2 5 3 2\n", "2 1 1 10\n1 3 5 3 2\n",
            "2 1 1\n", "2 1 1 10\n1 2 5 3\n",
        ]
        with TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "teste.dat"
            for texto in casos:
                with self.subTest(texto=texto):
                    caminho.write_text(texto, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        ler_grafo(caminho)

    def test_construcao_nas_doze_instancias_com_tres_alphas(self):
        pasta = Path(__file__).resolve().parent / "ioad"
        for numero in range(1, 13):
            grafo = ler_grafo(pasta / f"ioad{numero:02d}.dat")
            for alpha in (0, 0.5, 1):
                with self.subTest(instancia=numero, alpha=alpha):
                    random.seed(42)
                    arvore = construir_arborescencia(grafo, alpha)
                    self.assertEqual(len(arvore["pred"]), grafo["n"] + 1)
                    self.assertEqual(len(arvore["prensa"]), grafo["n"] + 1)
                    self.assertIsNone(arvore["pred"][0])
                    self.assertIsNone(arvore["pred"][grafo["raiz"]])
                    self.assertFalse(any(arvore["prensa"]))
                    self.assertEqual(sum(i is not None for i in arvore["pred"]), grafo["n"] - 1)
                    self.assertTrue(alcanca_todos(grafo, arvore["pred"]))
                    for escritorio in range(1, grafo["n"] + 1):
                        if escritorio != grafo["raiz"]:
                            self.assertEqual(grafo["arcos"][arvore["pred"][escritorio]]["destino"], escritorio)

    def test_rcl_da_construcao(self):
        grafo = criar_grafo(4, [(1, 2), (1, 3), (1, 4), (2, 3)])
        for arco, custo in zip(grafo["arcos"], [10, 20, 15, 1]):
            arco["custo_normal"] = custo
        for alpha, esperada in ((0, [0]), (0.5, [0, 2]), (1, [0, 1, 2])):
            with self.subTest(alpha=alpha):
                with patch("construcao.choice", side_effect=lambda rcl: rcl[0]) as sorteio:
                    arvore = construir_arborescencia(grafo, alpha)
                self.assertEqual(sorteio.call_args_list[0].args[0], esperada)
                self.assertTrue(alcanca_todos(grafo, arvore["pred"]))

    def test_construcao_rejeita_alpha_invalido_e_grafo_desconectado(self):
        grafo = criar_grafo(3, [(1, 2)])
        for alpha in (-1, 2, float("nan")):
            with self.assertRaises(ValueError):
                construir_arborescencia(grafo, alpha)
        with self.assertRaises(ValueError):
            construir_arborescencia(grafo, 0.5)


class TesteAvaliacaoTroca(unittest.TestCase):
    def setUp(self):
        self.grafo = criar_grafo(3, [(1, 2), (1, 3)] + [(2, 3)] * 5)
        self.grafo["orcamento"] = 1
        custos = [(10, 4, 1), (20, 10, 1), (15, 3, 1), (25, 15, 1),
                  (16, 10, 1), (21, 0, 1), (12, 0, 2)]
        for arco, (normal, prensa, instalacao) in zip(self.grafo["arcos"], custos):
            arco.update(custo_normal=normal, custo_prensa=prensa, custo_instalacao=instalacao)
        inicial = {"pred": [None, None, 0, 1], "prensa": [False] * 4}
        self.atual = instalar_prensas(self.grafo, inicial)
        self.assertEqual(calcular_custo_e_orcamento(self.grafo, self.atual), (20, 1))

    def conferir_troca(self, troca, esperado):
        self.assertIn(troca, gerar_vizinhanca(self.grafo, self.atual)["trocas_validas"])
        copia_atual = deepcopy(self.atual)
        copia_grafo = deepcopy(self.grafo)
        candidata, custo = avaliar_troca(self.grafo, self.atual, troca)
        self.assertEqual(self.atual, copia_atual)
        self.assertEqual(self.grafo, copia_grafo)
        self.assertIsNot(candidata["pred"], self.atual["pred"])
        self.assertIsNot(candidata["prensa"], self.atual["prensa"])
        self.assertEqual(candidata["pred"][troca[0]], troca[1])
        self.assertEqual(custo, esperado)
        self.assertEqual(custo, enumerar_custo_otimo(self.grafo, candidata))
        custo_direto, gasto = calcular_custo_e_orcamento(self.grafo, candidata)
        self.assertEqual(custo, custo_direto)
        self.assertLessEqual(gasto, self.grafo["orcamento"])
        self.assertTrue(alcanca_todos(self.grafo, candidata["pred"]))
        self.assertIsNone(candidata["pred"][self.grafo["raiz"]])
        self.assertFalse(candidata["prensa"][self.grafo["raiz"]])
        for escritorio in range(self.grafo["n"] + 1):
            if escritorio != troca[0]:
                self.assertEqual(candidata["pred"][escritorio], self.atual["pred"][escritorio])
        return candidata, custo

    def test_troca_que_melhora(self):
        self.conferir_troca((3, 2), 13)

    def test_troca_que_piora(self):
        self.conferir_troca((3, 3), 25)

    def test_troca_que_mantem_custo(self):
        self.conferir_troca((3, 4), 20)

    def test_aumenta_normal_mas_reduz_custo_final(self):
        candidata, custo = self.conferir_troca((3, 5), 10)
        self.assertEqual(somar_custos_normais(self.grafo, self.atual), 30)
        self.assertEqual(somar_custos_normais(self.grafo, candidata), 31)
        self.assertLess(custo, calcular_custo_e_orcamento(self.grafo, self.atual)[0])

    def test_redistribui_prensa_para_arco_que_nao_foi_trocado(self):
        candidata, _ = self.conferir_troca((3, 4), 20)
        self.assertEqual(self.atual["prensa"], [False, False, False, True])
        self.assertEqual(candidata["prensa"], [False, False, True, False])

    def test_instalacao_que_excede_orcamento_nao_e_escolhida(self):
        candidata, _ = self.conferir_troca((3, 6), 16)
        self.assertFalse(candidata["prensa"][3])

    def test_soma_fornecida_e_atualizacao_incremental(self):
        # Soma normal 30 - arco removido 20 + arco inserido 21 = 31.
        # Economia ótima 21; custo final 31 - 21 = 10.
        with patch("busca_local.sum", side_effect=AssertionError("Não recalcular a soma"), create=True):
            candidata, custo = avaliar_troca(self.grafo, self.atual, (3, 5), soma_custos_normais=30)
        self.assertEqual(somar_custos_normais(self.grafo, candidata), 31)
        self.assertEqual(custo, 10)

    def test_mochila_compativel_com_chamadas_anteriores(self):
        apenas_solucao = instalar_prensas(self.grafo, self.atual)
        solucao, economia = instalar_prensas(self.grafo, self.atual, retornar_economia=True)
        self.assertIsInstance(apenas_solucao, dict)
        self.assertEqual(solucao, apenas_solucao)
        self.assertEqual(economia, 10)

    def test_copias_independentes_durante_a_mochila_e_em_caso_de_erro(self):
        original = deepcopy(self.atual)

        def mochila_com_erro(grafo, candidata, retornar_economia=False):
            self.assertIsNot(candidata["pred"], self.atual["pred"])
            self.assertIsNot(candidata["prensa"], self.atual["prensa"])
            self.assertEqual(candidata["pred"][3], 2)
            self.assertTrue(retornar_economia)
            candidata["pred"][2] = None
            candidata["prensa"][2] = True
            self.assertEqual(self.atual, original)
            raise ValueError("Erro simulado")

        with patch("busca_local.instalar_prensas", side_effect=mochila_com_erro):
            with self.assertRaises(ValueError):
                avaliar_troca(self.grafo, self.atual, (3, 2))
        self.assertEqual(self.atual, original)

    def test_alterar_candidata_depois_nao_modifica_original(self):
        original = deepcopy(self.atual)
        candidata, _ = avaliar_troca(self.grafo, self.atual, (3, 2))
        candidata["pred"][2] = None
        candidata["prensa"][2] = True
        self.assertEqual(self.atual, original)

    def test_todas_as_trocas_em_vinte_exemplos_pequenos(self):
        gerador = Random(123)
        for numero in range(20):
            n = gerador.randrange(2, 6)
            extremos = [(i, j) for i in range(1, n + 1) for j in range(1, n + 1) if i != j]
            grafo = criar_grafo(n, extremos)
            grafo["orcamento"] = gerador.randrange(7)
            for arco in grafo["arcos"]:
                arco["custo_normal"] = gerador.randrange(1, 21)
                arco["custo_prensa"] = gerador.randrange(arco["custo_normal"] + 1)
                arco["custo_instalacao"] = gerador.randrange(5)
            pred = [None] * (n + 1)
            for escritorio in range(2, n + 1):
                pred[escritorio] = extremos.index((gerador.randrange(1, escritorio), escritorio))
            atual = instalar_prensas(grafo, {"pred": pred, "prensa": [False] * (n + 1)})
            original = deepcopy(atual)
            soma = somar_custos_normais(grafo, atual)
            for troca in gerar_vizinhanca(grafo, atual)["trocas_validas"]:
                with self.subTest(exemplo=numero, troca=troca):
                    candidata, custo = avaliar_troca(grafo, atual, troca, soma)
                    self.assertEqual(custo, enumerar_custo_otimo(grafo, candidata))
                    self.assertEqual(custo, calcular_custo_e_orcamento(grafo, candidata)[0])
                    self.assertLessEqual(calcular_custo_e_orcamento(grafo, candidata)[1], grafo["orcamento"])
                    self.assertTrue(alcanca_todos(grafo, candidata["pred"]))
                    self.assertEqual(atual, original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
