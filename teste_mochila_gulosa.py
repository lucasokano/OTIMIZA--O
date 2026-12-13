"""Testes da seleção gulosa e do registro de tempos da comparação."""

from copy import deepcopy
from random import Random
import unittest

from experimento_mochila_gulosa import medir, resumir
from mochila_gulosa import instalar_prensas_gulosa
from mochila_numba import instalar_prensas
from teste_mochila import criar_exemplo, enumerar_economia


class TesteMochilaGulosa(unittest.TestCase):
    def conferir(self, itens, orcamento):
        grafo, arvore = criar_exemplo(itens, orcamento)
        arvore["prensa"] = [True] * (grafo["n"] + 1)
        copia_arvore, copia_grafo = deepcopy(arvore), deepcopy(grafo)
        solucao, economia = instalar_prensas_gulosa(grafo, arvore, True)
        _, otima = instalar_prensas(grafo, arvore, True)
        self.assertEqual(otima, enumerar_economia(grafo, arvore))
        self.assertLessEqual(economia, otima)
        self.assertGreaterEqual(economia, 0)
        gasto = sum(grafo["arcos"][solucao["pred"][j]]["custo_instalacao"]
                    for j in range(2, grafo["n"] + 1) if solucao["prensa"][j])
        self.assertLessEqual(gasto, orcamento)
        economia_conferida = sum(normal - prensa for (normal, prensa, _), ativa in
                                 zip(itens, solucao["prensa"][2:]) if ativa)
        self.assertEqual(economia, economia_conferida)
        self.assertEqual(arvore, copia_arvore)
        self.assertEqual(grafo, copia_grafo)
        self.assertEqual(solucao["pred"], arvore["pred"])
        self.assertIsNot(solucao["pred"], arvore["pred"])
        self.assertIsNot(solucao["prensa"], arvore["prensa"])
        self.assertFalse(solucao["prensa"][0])
        self.assertFalse(solucao["prensa"][1])
        self.assertTrue(all(type(v) is bool for v in solucao["prensa"]))
        self.assertEqual(instalar_prensas_gulosa(grafo, arvore), solucao)
        return solucao, economia, otima

    def test_continua_quando_item_nao_cabe(self):
        solucao, economia, _ = self.conferir([(100, 0, 20), (12, 0, 3), (4, 0, 2)], 5)
        self.assertEqual(solucao["prensa"], [False, False, False, True, True])
        self.assertEqual(economia, 16)

    def test_zero_gratuitas_e_beneficios_nao_positivos(self):
        solucao, economia, _ = self.conferir([(10, 0, 0), (5, 5, 0), (3, 4, 0), (5, 0, 1)], 0)
        self.assertEqual(solucao["prensa"], [False, False, True, False, False, False])
        self.assertEqual(economia, 10)
        self.conferir([], 0)
        self.conferir([(1, 0, 2)], 1)

    def test_desempate_por_escritorio(self):
        solucao, _, _ = self.conferir([(10, 0, 2), (15, 0, 3)], 3)
        self.assertEqual(solucao["prensa"][2:], [True, False])

    def test_ordena_razoes_sem_arredondamento(self):
        # Razões diferentes que seriam iguais em ponto flutuante.
        grafo, arvore = criar_exemplo([(2**60, 0, 1), (2**60 + 1, 0, 1)], 1)
        solucao = instalar_prensas_gulosa(grafo, arvore)
        self.assertEqual(solucao["prensa"][2:], [False, True])

    def test_gulosa_pode_perder_otimalidade(self):
        _, economia, otima = self.conferir([(60, 0, 10), (100, 0, 20), (120, 0, 30)], 50)
        self.assertEqual((economia, otima), (160, 220))

    def test_200_casos_com_enumeracao_e_numba(self):
        gerador = Random(73)
        for numero in range(200):
            itens = [(gerador.randrange(30), gerador.randrange(30), gerador.randrange(12))
                     for _ in range(gerador.randrange(8))]
            with self.subTest(numero=numero):
                self.conferir(itens, gerador.randrange(20))

    def test_raiz_diferente_e_apenas_arcos_selecionados(self):
        grafo = {"n": 2, "raiz": 2, "orcamento": 1, "arcos": [
            {"origem": 2, "destino": 1, "custo_normal": 10, "custo_prensa": 2, "custo_instalacao": 1},
            {"origem": 2, "destino": 1, "custo_normal": 1000, "custo_prensa": 0, "custo_instalacao": 0}]}
        arvore = {"pred": [None, 0, None], "prensa": [False] * 3}
        solucao, economia = instalar_prensas_gulosa(grafo, arvore, True)
        self.assertEqual(economia, 8)
        self.assertEqual(solucao["prensa"], [False, True, False])

    def test_rejeita_entradas_invalidas(self):
        for predecessor in (None, -1, 99, True):
            grafo, arvore = criar_exemplo([(10, 0, 1)], 1)
            arvore["pred"][2] = predecessor
            with self.assertRaises(ValueError):
                instalar_prensas_gulosa(grafo, arvore)
        for campo, valor in (("destino", 1), ("custo_instalacao", -1)):
            grafo, arvore = criar_exemplo([(10, 0, 1)], 1)
            grafo["arcos"][0][campo] = valor
            with self.assertRaises(ValueError):
                instalar_prensas_gulosa(grafo, arvore)
        grafo, arvore = criar_exemplo([], -1)
        with self.assertRaises(ValueError):
            instalar_prensas_gulosa(grafo, arvore)
        grafo["orcamento"] = 0
        arvore["pred"] = []
        with self.assertRaises(ValueError):
            instalar_prensas_gulosa(grafo, arvore)

    def test_medicao_e_consolidacao(self):
        grafo, arvore = criar_exemplo([(10, 0, 1)], 1)
        resposta, tempo, desvio, repeticoes = medir(instalar_prensas_gulosa, grafo, arvore, 0.0001, 3)
        self.assertEqual(resposta[1], 10)
        self.assertGreater(tempo, 0)
        self.assertGreaterEqual(desvio, 0)
        self.assertGreaterEqual(repeticoes, 1)
        registros = [{"instancia": "teste", "alpha": 0, "semente": s,
                      "ordem_medicao": "exato_guloso", "tempo_exato_segundos": 2 + s,
                      "tempo_guloso_segundos": 1, "indefinido": None} for s in range(3)]
        resumo = resumir(registros)[0]
        self.assertEqual(resumo["execucoes"], 3)
        self.assertEqual(resumo["tempo_exato_segundos_medio"], 3)
        self.assertEqual(resumo["tempo_exato_segundos_desvio_padrao_amostral"], 1)
        self.assertEqual(resumo["fator_razao_tempos_totais"], 3)
        self.assertIsNone(resumo["indefinido_medio"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
