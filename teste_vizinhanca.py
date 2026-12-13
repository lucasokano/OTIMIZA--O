"""Testes de vizinhança, preservação da solução e registros do experimento."""

from copy import deepcopy
import csv
from io import StringIO
from math import isclose
from pathlib import Path
from random import Random
from statistics import mean, stdev
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import experimento_vizinhanca
from vizinhanca import gerar_vizinhanca


def criar_grafo(n, extremos, raiz=1):
    grafo = {
        "n": n, "m": len(extremos), "raiz": raiz, "orcamento": 10,
        "arcos": [], "entrada": [[] for _ in range(n + 1)],
        "saida": [[] for _ in range(n + 1)],
    }
    for identificador, (origem, destino) in enumerate(extremos):
        grafo["arcos"].append({
            "origem": origem, "destino": destino, "custo_normal": 10,
            "custo_prensa": 5, "custo_instalacao": 1,
        })
        grafo["entrada"][destino].append(identificador)
        grafo["saida"][origem].append(identificador)
    return grafo


def alcanca_todos(grafo, pred):
    # Verificação independente: percorre os arcos selecionados a partir da raiz.
    alcancados = {grafo["raiz"]}
    while True:
        quantidade_anterior = len(alcancados)
        for identificador in pred:
            if identificador is not None:
                arco = grafo["arcos"][identificador]
                if arco["origem"] in alcancados:
                    alcancados.add(arco["destino"])
        if len(alcancados) == quantidade_anterior:
            return len(alcancados) == grafo["n"]


class TesteVizinhanca(unittest.TestCase):
    def setUp(self):
        self.grafo = criar_grafo(4, [
            (1, 2), (2, 3), (1, 4), (3, 2), (4, 2), (3, 3), (2, 4),
            (3, 4), (4, 3), (4, 1), (1, 2), (2, 2), (3, 1), (2, 3),
        ])
        self.arvore = {"pred": [None, None, 0, 1, 2], "prensa": [False, False, True, False, True]}

    def test_trocas_validas(self):
        resultado = gerar_vizinhanca(self.grafo, self.arvore)
        self.assertEqual(resultado["trocas_validas"], [(2, 4), (2, 10), (3, 8), (3, 13), (4, 6), (4, 7)])
        self.assertEqual(resultado["trocas_candidatas"], 9)
        self.assertEqual(resultado["trocas_invalidas"], 3)
        self.assertEqual(resultado["trocas_candidatas"], len(resultado["trocas_validas"]) + resultado["trocas_invalidas"])

    def test_rejeita_ciclo(self):
        # 3 é descendente de 2; a troca 3 -> 2 fecharia 2 -> 3 -> 2.
        resultado = gerar_vizinhanca(self.grafo, self.arvore)
        self.assertNotIn((2, 3), resultado["trocas_validas"])

    def test_rejeita_lacos(self):
        resultado = gerar_vizinhanca(self.grafo, self.arvore)
        self.assertNotIn((3, 5), resultado["trocas_validas"])
        self.assertNotIn((2, 11), resultado["trocas_validas"])

    def test_preserva_raiz_e_ignora_arcos_atuais(self):
        resultado = gerar_vizinhanca(self.grafo, self.arvore)
        for escritorio, identificador in resultado["trocas_validas"]:
            self.assertNotEqual(escritorio, self.grafo["raiz"])
            self.assertNotEqual(identificador, self.arvore["pred"][escritorio])
        self.assertIsNone(self.arvore["pred"][self.grafo["raiz"]])

    def test_preserva_solucao_e_grafo(self):
        copia_arvore = deepcopy(self.arvore)
        copia_grafo = deepcopy(self.grafo)
        gerar_vizinhanca(self.grafo, self.arvore)
        self.assertEqual(self.arvore, copia_arvore)
        self.assertEqual(self.grafo, copia_grafo)

    def test_sem_duplicatas_e_arcos_paralelos_distintos(self):
        trocas = gerar_vizinhanca(self.grafo, self.arvore)["trocas_validas"]
        self.assertEqual(len(trocas), len(set(trocas)))
        # Permissões paralelas possuem identificadores distintos, não são duplicatas.
        self.assertIn((2, 10), trocas)
        self.assertIn((3, 13), trocas)

    def test_sem_candidatas(self):
        grafo = criar_grafo(3, [(1, 2), (2, 3), (3, 1)])
        arvore = {"pred": [None, None, 0, 1], "prensa": [False] * 4}
        self.assertEqual(gerar_vizinhanca(grafo, arvore), {
            "trocas_candidatas": 0, "trocas_validas": [], "trocas_invalidas": 0,
        })

    def test_raiz_diferente_de_um(self):
        grafo = criar_grafo(3, [(2, 1), (1, 3), (3, 1), (2, 3), (3, 2), (2, 2), (1, 1)], raiz=2)
        arvore = {"pred": [None, 0, None, 1], "prensa": [False] * 4}
        resultado = gerar_vizinhanca(grafo, arvore)
        self.assertEqual(resultado["trocas_validas"], [(3, 3)])
        self.assertEqual(resultado["trocas_candidatas"], 3)
        self.assertEqual(resultado["trocas_invalidas"], 2)

    def test_classificacao_contra_alcancabilidade_independente(self):
        gerador = Random(42)
        for numero in range(30):
            n = gerador.randrange(2, 8)
            extremos = [(i, j) for i in range(1, n + 1) for j in range(1, n + 1)]
            grafo = criar_grafo(n, extremos)
            pred = [None] * (n + 1)
            for escritorio in range(2, n + 1):
                origem = gerador.randrange(1, escritorio)
                pred[escritorio] = extremos.index((origem, escritorio))
            arvore = {"pred": pred, "prensa": [False] * (n + 1)}
            esperadas = []
            candidatas = 0
            for escritorio in range(2, n + 1):
                for identificador in grafo["entrada"][escritorio]:
                    if identificador == pred[escritorio]:
                        continue
                    candidatas += 1
                    copia = pred.copy()
                    copia[escritorio] = identificador
                    if alcanca_todos(grafo, copia):
                        esperadas.append((escritorio, identificador))
            with self.subTest(exemplo=numero):
                resultado = gerar_vizinhanca(grafo, arvore)
                self.assertEqual(resultado["trocas_validas"], esperadas)
                self.assertEqual(resultado["trocas_candidatas"], candidatas)
                self.assertEqual(resultado["trocas_invalidas"], candidatas - len(esperadas))


class TesteExperimentoVizinhanca(unittest.TestCase):
    def test_tempos_invalidos_ou_duplicados(self):
        with TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "tempos.csv"
            for registros in (["ioad01,0,-1"], ["ioad01,0,nan"], ["ioad01,0,inf"], ["ioad01,0,1", "ioad01,0,2"]):
                caminho.write_text(
                    "instancia,alpha,tempo_mochila_segundos_medio\n" + "\n".join(registros) + "\n",
                    encoding="utf-8",
                )
                with self.subTest(registros=registros):
                    with self.assertRaises(ValueError):
                        experimento_vizinhanca.ler_tempos_mochila(caminho)

    def test_csvs_sem_executar_mochila(self):
        grafo = criar_grafo(3, [(1, 2), (1, 3), (2, 3), (3, 2), (2, 2), (3, 1)])
        with TemporaryDirectory() as pasta:
            resultados = Path(pasta) / "resultados"
            resultados.mkdir()
            referencia = resultados / "mochila_consolidados.csv"
            with referencia.open("w", encoding="utf-8", newline="") as arquivo:
                escritor = csv.writer(arquivo)
                escritor.writerow(["instancia", "alpha", "tempo_mochila_segundos_medio"])
                for numero in range(1, 13):
                    for alpha in (0, 0.25, 0.5, 0.75, 1):
                        escritor.writerow([f"ioad{numero:02d}", alpha, (numero + alpha) / 1000])
            referencia_original = referencia.read_bytes()
            with (
                patch.object(experimento_vizinhanca, "__file__", str(Path(pasta) / "experimento_vizinhanca.py")),
                patch.object(experimento_vizinhanca, "ler_grafo", return_value=grafo) as leitura,
                patch("mochila.instalar_prensas", side_effect=AssertionError("Não executar a mochila")),
                patch("sys.stdout", new_callable=StringIO),
            ):
                experimento_vizinhanca.main()
            self.assertEqual(leitura.call_count, 12)
            self.assertEqual(referencia.read_bytes(), referencia_original)
            with (resultados / "vizinhanca_individuais.csv").open(encoding="utf-8", newline="") as arquivo:
                individuais = list(csv.DictReader(arquivo))
            with (resultados / "vizinhanca_consolidados.csv").open(encoding="utf-8", newline="") as arquivo:
                consolidados = list(csv.DictReader(arquivo))
            self.assertEqual(len(individuais), 1800)
            self.assertEqual(len(consolidados), 60)
            for resumo in consolidados:
                grupo = [r for r in individuais if (r["instancia"], r["alpha"]) == (resumo["instancia"], resumo["alpha"])]
                self.assertEqual(sorted(int(r["semente"]) for r in grupo), list(range(30)))
                esperado_mochila = (int(resumo["instancia"][-2:]) + float(resumo["alpha"])) / 1000
                self.assertEqual(float(resumo["tempo_mochila_referencia_segundos"]), esperado_mochila)
                for registro in grupo:
                    candidatas = int(registro["trocas_candidatas"])
                    validas = int(registro["trocas_validas"])
                    self.assertEqual(candidatas, validas + int(registro["trocas_invalidas"]))
                    self.assertAlmostEqual(float(registro["percentual_trocas_validas"]), 100 * validas / candidatas)
                    medido = float(registro["tempo_vizinhanca_medido_segundos"])
                    estimado = float(registro["tempo_varredura_estimado_segundos"])
                    self.assertGreaterEqual(medido, 0)
                    self.assertTrue(isclose(estimado, medido + validas * esperado_mochila))
                for metrica in ("trocas_candidatas", "trocas_validas", "trocas_invalidas", "percentual_trocas_validas", "tempo_vizinhanca_medido_segundos", "tempo_varredura_estimado_segundos"):
                    valores = [float(r[metrica]) for r in grupo]
                    self.assertAlmostEqual(float(resumo[f"{metrica}_minimo"]), min(valores))
                    self.assertAlmostEqual(float(resumo[f"{metrica}_maximo"]), max(valores))
                    self.assertAlmostEqual(float(resumo[f"{metrica}_medio"]), mean(valores))
                    self.assertAlmostEqual(float(resumo[f"{metrica}_desvio_padrao_amostral"]), stdev(valores))


if __name__ == "__main__":
    unittest.main(verbosity=2)
