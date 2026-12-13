"""Compara custos, economias e escolhas de prensas com Python e enumeração."""

from copy import deepcopy
import csv
from io import StringIO
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import experimento_mochila_numba as experimento
from mochila import instalar_prensas as instalar_original
from mochila_numba import _resolver_mochila, instalar_prensas as instalar_numba
from teste_busca_local import calcular_custo_e_orcamento, enumerar_custo_otimo
from teste_mochila import criar_exemplo, enumerar_economia


class TesteMochilaNumba(unittest.TestCase):
    def conferir(self, grafo, arvore):
        copia_arvore = deepcopy(arvore)
        copia_grafo = deepcopy(grafo)
        original, economia_original = instalar_original(grafo, arvore, retornar_economia=True)
        compilada, economia_compilada = instalar_numba(grafo, arvore, retornar_economia=True)
        self.assertEqual(compilada, original)
        self.assertEqual(economia_compilada, economia_original)
        self.assertEqual(economia_compilada, enumerar_economia(grafo, arvore))
        custo, gasto = calcular_custo_e_orcamento(grafo, compilada)
        self.assertEqual(custo, enumerar_custo_otimo(grafo, arvore))
        self.assertEqual((custo, gasto), calcular_custo_e_orcamento(grafo, original))
        self.assertLessEqual(gasto, grafo["orcamento"])
        self.assertEqual(arvore, copia_arvore)
        self.assertEqual(grafo, copia_grafo)
        self.assertIsNot(compilada["pred"], arvore["pred"])
        self.assertIsNot(compilada["prensa"], arvore["prensa"])
        self.assertTrue(all(type(v) is bool for v in compilada["prensa"]))
        self.assertIs(type(economia_compilada), int)
        self.assertEqual(instalar_numba(grafo, arvore), original)
        return compilada

    def test_casos_especiais_e_desempate(self):
        casos = [
            ([(20, 8, 6), (20, 11, 5), (20, 11, 5)], 10),
            ([(10, 3, 1), (20, 5, 2)], 0),
            ([(10, 3, 0), (20, 5, 0), (8, 0, 1)], 0),
            ([(10, 3, 20), (20, 5, 30)], 10),
            ([(10, 5, 1), (10, 5, 1)], 1),
            ([(10, 10, 0), (5, 8, 1)], 5),
            ([], 10),
        ]
        for itens, orcamento in casos:
            with self.subTest(itens=itens, orcamento=orcamento):
                grafo, arvore = criar_exemplo(itens, orcamento)
                self.conferir(grafo, arvore)

    def test_duzentos_exemplos_aleatorios_com_enumeração(self):
        gerador = Random(42)
        for numero in range(200):
            itens = [(gerador.randrange(26), gerador.randrange(26), gerador.randrange(11))
                     for _ in range(gerador.randrange(1, 8))]
            grafo, arvore = criar_exemplo(itens, gerador.randrange(14))
            arvore["prensa"][2:] = [bool(gerador.randrange(2)) for _ in itens]
            with self.subTest(exemplo=numero):
                self.conferir(grafo, arvore)

    def test_raiz_diferente_de_um_e_arco_zero(self):
        grafo = {"n": 2, "raiz": 2, "orcamento": 1, "arcos": [
            {"origem": 2, "destino": 1, "custo_normal": 10, "custo_prensa": 3, "custo_instalacao": 1},
        ]}
        arvore = {"pred": [None, 0, None], "prensa": [False] * 3}
        self.assertEqual(self.conferir(grafo, arvore)["prensa"], [False, True, False])

    def test_nao_considera_arco_fora_da_arvore(self):
        grafo, arvore = criar_exemplo([(10, 3, 1)], 1)
        grafo["arcos"].append({"origem": 1, "destino": 2, "custo_normal": 2**100,
                               "custo_prensa": 0, "custo_instalacao": 0})
        self.conferir(grafo, arvore)

    def test_limites_int64_sem_overflow(self):
        maximo = int(np.iinfo(np.int64).max)
        casos = [([(maximo, 0, 0)], 0), ([(maximo - 1, 0, 0), (1, 0, 0)], 0),
                 ([(maximo, 0, 0), (0, maximo + 1, 0)], 0),
                 ([(10**30, 10**30 - 3, 1)], 1), ([(10, 0, maximo)], 0)]
        for itens, orcamento in casos:
            with self.subTest(itens=itens):
                grafo, arvore = criar_exemplo(itens, orcamento)
                self.conferir(grafo, arvore)

    def test_rejeita_overflow_antes_de_chamar_nucleo(self):
        maximo = int(np.iinfo(np.int64).max)
        casos = [([(maximo + 1, 0, 0)], 0), ([(0, maximo + 2, 0)], 0),
                 ([(maximo, 0, 0), (1, 0, 0)], 0), ([(10, 0, maximo + 1)], 0),
                 ([(10, 0, 1)], maximo), ([(10, 0, 1), (10, 0, 1)], maximo // 2)]
        for itens, orcamento in casos:
            with self.subTest(itens=itens, orcamento=orcamento):
                grafo, arvore = criar_exemplo(itens, orcamento)
                with patch("mochila_numba._resolver_mochila", side_effect=AssertionError("Não alocar a DP")):
                    with self.assertRaises(OverflowError):
                        instalar_numba(grafo, arvore)

    def test_mesmas_rejeicoes_para_predecessores_invalidos(self):
        for identificador in (None, -1, 99, True):
            grafo, arvore = criar_exemplo([(10, 2, 1)], 1)
            arvore["pred"][2] = identificador
            for funcao in (instalar_original, instalar_numba):
                with self.subTest(funcao=funcao.__module__, predecessor=identificador):
                    with self.assertRaises(ValueError):
                        funcao(grafo, arvore)

    def test_nucleo_compilado_sem_modo_objeto_ou_paralelismo(self):
        grafo, arvore = criar_exemplo([(10, 2, 1)], 1)
        self.conferir(grafo, arvore)
        self.assertTrue(_resolver_mochila.nopython_signatures)
        self.assertFalse(_resolver_mochila.targetoptions.get("parallel", False))
        self.assertFalse(_resolver_mochila.targetoptions.get("fastmath", False))


class TesteComparacaoNumba(unittest.TestCase):
    def test_csvs_com_arvores_artificiais(self):
        grafo, _ = criar_exemplo([(10, 3, 1), (20, 5, 2)], 2)
        with TemporaryDirectory() as pasta:
            with (
                patch("sys.argv", ["experimento_mochila_numba.py", "--resultados", pasta]),
                patch("sys.stdout", new_callable=StringIO),
                patch.object(experimento, "ler_grafo", return_value=grafo) as leitura,
                patch.object(experimento, "medir_compilacao", return_value=(1.0, 0.001)),
            ):
                experimento.main()
            self.assertEqual(leitura.call_count, 4)
            with (Path(pasta) / "comparacao_mochila_numba_individuais.csv").open(encoding="utf-8", newline="") as arquivo:
                individuais = list(csv.DictReader(arquivo))
            with (Path(pasta) / "comparacao_mochila_numba_consolidados.csv").open(encoding="utf-8", newline="") as arquivo:
                resumos = list(csv.DictReader(arquivo))
            metadados = json.loads((Path(pasta) / "comparacao_mochila_numba_metadados.json").read_text(encoding="utf-8"))
        self.assertEqual(len(individuais), 24)
        self.assertEqual(len(resumos), 8)
        self.assertEqual(metadados["processos"], 1)
        self.assertEqual(metadados["tempo_compilacao_inicial_segundos"], 1.0)
        self.assertEqual({r["ordem_medicao"] for r in individuais}, {"python_numba", "numba_python"})
        for registro in individuais:
            self.assertEqual(registro["custos_iguais"], "True")
            self.assertEqual(registro["economias_iguais"], "True")
            self.assertEqual(registro["prensas_iguais"], "True")
            self.assertAlmostEqual(float(registro["fator_aceleracao"]), float(registro["tempo_python_segundos"]) / float(registro["tempo_numba_segundos"]))
        for resumo in resumos:
            grupo = [r for r in individuais if (r["instancia"], r["alpha"]) == (resumo["instancia"], resumo["alpha"])]
            self.assertEqual(sorted(int(r["semente"]) for r in grupo), [0, 1, 2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
