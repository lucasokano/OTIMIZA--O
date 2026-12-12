"""Testes da mochila contra enumeração exaustiva em instâncias pequenas."""

from copy import deepcopy
import csv
from io import StringIO
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean, stdev
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import experimento_mochila
from mochila import instalar_prensas


def criar_exemplo(itens, orcamento):
    # Cada item é uma tupla (custo normal, custo com prensa, instalação).
    n = len(itens) + 1
    grafo = {
        "n": n, "m": len(itens), "raiz": 1, "orcamento": orcamento,
        "arcos": [], "entrada": [[] for _ in range(n + 1)],
        "saida": [[] for _ in range(n + 1)],
    }
    pred = [None] * (n + 1)
    for identificador, (normal, prensa, instalacao) in enumerate(itens):
        destino = identificador + 2
        grafo["arcos"].append({
            "origem": 1, "destino": destino, "custo_normal": normal,
            "custo_prensa": prensa, "custo_instalacao": instalacao,
        })
        grafo["entrada"][destino].append(identificador)
        grafo["saida"][1].append(identificador)
        pred[destino] = identificador
    return grafo, {"pred": pred, "prensa": [False] * (n + 1)}


def enumerar_economia(grafo, arborescencia):
    selecionados = [grafo["arcos"][i] for i in arborescencia["pred"] if i is not None]
    melhor = 0
    for combinacao in product((False, True), repeat=len(selecionados)):
        gasto = sum(a["custo_instalacao"] for a, usa in zip(selecionados, combinacao) if usa)
        if gasto <= grafo["orcamento"]:
            economia = sum(
                a["custo_normal"] - a["custo_prensa"]
                for a, usa in zip(selecionados, combinacao) if usa
            )
            melhor = max(melhor, economia)
    return melhor


class TesteMochila(unittest.TestCase):
    def conferir_otimo(self, grafo, original):
        copia_original = deepcopy(original)
        copia_grafo = deepcopy(grafo)
        resultado = instalar_prensas(grafo, original)
        self.assertEqual(original, copia_original)
        self.assertEqual(grafo, copia_grafo)
        self.assertEqual(resultado["pred"], original["pred"])
        self.assertIsNot(resultado["pred"], original["pred"])
        self.assertIsNot(resultado["prensa"], original["prensa"])
        self.assertEqual(len(resultado["prensa"]), grafo["n"] + 1)
        self.assertFalse(resultado["prensa"][0])
        self.assertFalse(resultado["prensa"][grafo["raiz"]])
        economia = 0
        gasto = 0
        for escritorio, usa in enumerate(resultado["prensa"]):
            if usa:
                arco = grafo["arcos"][resultado["pred"][escritorio]]
                economia += arco["custo_normal"] - arco["custo_prensa"]
                gasto += arco["custo_instalacao"]
        self.assertLessEqual(gasto, grafo["orcamento"])
        self.assertEqual(economia, enumerar_economia(grafo, original))
        return resultado

    def test_combinacao_melhor_que_maior_beneficio_individual(self):
        grafo, arvore = criar_exemplo([(20, 8, 6), (20, 11, 5), (20, 11, 5)], 10)
        resultado = self.conferir_otimo(grafo, arvore)
        self.assertEqual(resultado["prensa"], [False, False, False, True, True])
        # Custo inicial 60, economia 18, custo final 42, instalação 10.

    def test_orcamento_zero(self):
        grafo, arvore = criar_exemplo([(10, 3, 1), (20, 5, 2)], 0)
        self.assertFalse(any(self.conferir_otimo(grafo, arvore)["prensa"]))

    def test_pesos_zero_e_orcamento_zero(self):
        grafo, arvore = criar_exemplo([(10, 3, 0), (20, 5, 0), (8, 0, 1)], 0)
        resultado = self.conferir_otimo(grafo, arvore)
        self.assertEqual(resultado["prensa"], [False, False, True, True, False])

    def test_itens_que_nao_cabem(self):
        grafo, arvore = criar_exemplo([(10, 3, 20), (20, 5, 30)], 10)
        self.assertFalse(any(self.conferir_otimo(grafo, arvore)["prensa"]))

    def test_empate(self):
        grafo, arvore = criar_exemplo([(10, 5, 1), (10, 5, 1)], 1)
        resultado = self.conferir_otimo(grafo, arvore)
        self.assertEqual(resultado["prensa"], [False, False, True, False])

    def test_sem_economia(self):
        grafo, arvore = criar_exemplo([(10, 10, 0), (5, 8, 1)], 5)
        self.assertFalse(any(self.conferir_otimo(grafo, arvore)["prensa"]))

    def test_somente_arcos_selecionados(self):
        grafo, arvore = criar_exemplo([(10, 3, 2)], 2)
        grafo["arcos"].append({
            "origem": 1, "destino": 2, "custo_normal": 1000,
            "custo_prensa": 0, "custo_instalacao": 0,
        })
        grafo["m"] += 1
        self.conferir_otimo(grafo, arvore)

    def test_sem_itens(self):
        grafo, arvore = criar_exemplo([], 10)
        self.conferir_otimo(grafo, arvore)

    def test_prensas_anteriores_nao_alteram_otimo(self):
        grafo, arvore = criar_exemplo([(10, 2, 10), (10, 5, 1)], 1)
        arvore["prensa"][2] = True
        self.conferir_otimo(grafo, arvore)

    def test_raiz_diferente_de_um(self):
        grafo = {
            "n": 2, "raiz": 2, "orcamento": 1,
            "arcos": [{"origem": 2, "destino": 1, "custo_normal": 10,
                       "custo_prensa": 3, "custo_instalacao": 1}],
        }
        arvore = {"pred": [None, 0, None], "prensa": [False] * 3}
        resultado = self.conferir_otimo(grafo, arvore)
        self.assertEqual(resultado["prensa"], [False, True, False])

    def test_cem_exemplos_aleatorios_contra_enumeracao(self):
        gerador = Random(42)
        for numero in range(100):
            itens = [(gerador.randrange(26), gerador.randrange(26), gerador.randrange(11))
                     for _ in range(gerador.randrange(1, 7))]
            grafo, arvore = criar_exemplo(itens, gerador.randrange(13))
            with self.subTest(exemplo=numero):
                self.conferir_otimo(grafo, arvore)

    def test_rejeita_predecessor_ausente(self):
        grafo, arvore = criar_exemplo([(10, 2, 1)], 1)
        arvore["pred"][2] = None
        with self.assertRaises(ValueError):
            instalar_prensas(grafo, arvore)


class TesteExperimento(unittest.TestCase):
    def test_csvs_com_grafo_artificial(self):
        grafo, _ = criar_exemplo([(10, 3, 1), (20, 5, 2)], 2)
        with TemporaryDirectory() as pasta:
            with (
                patch.object(experimento_mochila, "__file__", str(Path(pasta) / "experimento_mochila.py")),
                patch.object(experimento_mochila, "ler_grafo", return_value=grafo) as leitura,
                patch("sys.stdout", new_callable=StringIO),
            ):
                experimento_mochila.main()
            self.assertEqual(leitura.call_count, 12)
            with open(Path(pasta) / "resultados/mochila_individuais.csv", encoding="utf-8", newline="") as arquivo:
                individuais = list(csv.DictReader(arquivo))
            with open(Path(pasta) / "resultados/mochila_consolidados.csv", encoding="utf-8", newline="") as arquivo:
                consolidados = list(csv.DictReader(arquivo))
            self.assertEqual(len(individuais), 1800)
            self.assertEqual(len(consolidados), 60)
            for resumo in consolidados:
                grupo = [r for r in individuais if r["instancia"] == resumo["instancia"] and r["alpha"] == resumo["alpha"]]
                self.assertEqual(sorted(int(r["semente"]) for r in grupo), list(range(30)))
                valores = [int(r["custo_final"]) for r in grupo]
                self.assertEqual(float(resumo["custo_final_minimo"]), min(valores))
                self.assertEqual(float(resumo["custo_final_maximo"]), max(valores))
                self.assertEqual(float(resumo["custo_final_medio"]), mean(valores))
                self.assertEqual(float(resumo["custo_final_desvio_padrao_amostral"]), stdev(valores))


if __name__ == "__main__":
    unittest.main(verbosity=2)
