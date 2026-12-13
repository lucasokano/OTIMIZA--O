"""Testes pequenos das variantes e da retomada; não usa instâncias IOAD reais."""

from copy import deepcopy
import csv
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from busca_local import avaliar_troca, calcular_custo
import busca_local_variantes as variantes
import experimento_busca_local_variantes as experimento
from mochila import instalar_prensas as instalar_python
from mochila_gulosa import instalar_prensas_gulosa
from mochila_numba import instalar_prensas
from teste_first_improvement import criar_exemplo, Relogio
from teste_vizinhanca import criar_grafo, alcanca_todos
from vizinhanca import gerar_vizinhanca


class TesteVariantes(unittest.TestCase):
    def conferir_variante(self, funcao):
        grafo, arvore = criar_exemplo()
        copia, copia_grafo = deepcopy(arvore), deepcopy(grafo)
        dados = {}
        with patch("busca_local.perf_counter", return_value=0), patch.object(variantes, "perf_counter", return_value=0):
            final = funcao(grafo, arvore, 10, dados)
        self.assertEqual(arvore, copia)
        self.assertEqual(grafo, copia_grafo)
        self.assertIsNot(final["pred"], arvore["pred"])
        self.assertIsNot(final["prensa"], arvore["prensa"])
        self.assertTrue(alcanca_todos(grafo, final["pred"]))
        experimento.conferir_solucao(grafo, final)
        self.assertEqual(final, instalar_python(grafo, final))
        self.assertEqual(calcular_custo(grafo, final), dados["custo_final_exato"])
        self.assertLessEqual(dados["custo_final_exato"], dados["custo_inicial_exato"])
        self.assertEqual(dados["motivo_encerramento"], "otimo_local")
        self.assertEqual(dados["varreduras_completas"], 1)
        self.assertEqual(dados["chamadas_mochila"], dados["trocas_validas_avaliadas"])
        self.assertTrue(all(m["custo"] < m["custo_anterior"] for m in dados["melhorias"]))
        return grafo, final, dados

    def test_exata_first_improvement_reinicio_e_otimo_local(self):
        grafo, final, dados = self.conferir_variante(variantes.fazer_busca_local_exata)
        self.assertEqual([m["custo"] for m in dados["melhorias"]], [13, 10])
        self.assertEqual(dados["trocas_validas_avaliadas"], 10)
        self.assertEqual(dados["trocas_aceitas"], 2)
        self.assertEqual(dados["otimo_local_avaliador"], "exato")
        for troca in gerar_vizinhanca(grafo, final)["trocas_validas"]:
            _, custo = avaliar_troca(grafo, final, troca, instalador=instalar_prensas)
            self.assertGreaterEqual(custo, dados["custo_final_exato"])

    def test_hibrida_orcamento_ciclos_e_primeira_melhoria(self):
        _, _, dados = self.conferir_variante(variantes.fazer_busca_local_hibrida)
        self.assertEqual([m["custo"] for m in dados["melhorias"]], [13, 10])
        self.assertEqual(dados["otimo_local_avaliador"], "guloso")

    def test_ambas_rejeitam_iguais_e_piores(self):
        grafo, arvore = criar_exemplo()
        arvore["pred"][3] = 5
        arvore = instalar_prensas(grafo, arvore)
        for funcao in (variantes.fazer_busca_local_exata, variantes.fazer_busca_local_hibrida):
            dados = {}
            with patch("busca_local.perf_counter", return_value=0):
                final = funcao(grafo, arvore, float("inf"), dados)
            self.assertEqual(final, arvore)
            self.assertEqual(dados["trocas_aceitas"], 0)

    def test_hibrida_retorna_referencia_quando_melhoria_gulosa_piora_otimo(self):
        grafo = criar_grafo(4, [(1, 2), (1, 3), (1, 4), (2, 4)])
        grafo["orcamento"] = 50
        for arco, custos in zip(grafo["arcos"], [(60, 0, 10), (100, 0, 20), (120, 0, 30), (75, 10, 30)]):
            arco.update(zip(("custo_normal", "custo_prensa", "custo_instalacao"), custos))
        arvore = {"pred": [None, None, 0, 1, 2], "prensa": [False] * 5}
        dados = {}
        with patch("busca_local.perf_counter", return_value=0):
            final = variantes.fazer_busca_local_hibrida(grafo, arvore, float("inf"), dados)
        self.assertEqual(dados["custo_inicial_busca"], 120)
        self.assertEqual(dados["custo_final_busca"], 75)
        self.assertEqual(dados["trocas_aceitas"], 1)
        self.assertTrue(dados["retornou_inicial_exata"])
        self.assertEqual(dados["custo_final_exato"], 60)
        self.assertEqual(final["pred"], arvore["pred"])
        self.assertEqual(calcular_custo(grafo, final), 60)

    def test_instaladores_usados_em_todas_as_trocas(self):
        grafo, arvore = criar_exemplo()
        for funcao, instalador in ((variantes.fazer_busca_local_exata, instalar_prensas),
                                   (variantes.fazer_busca_local_hibrida, instalar_prensas_gulosa)):
            with patch("busca_local.perf_counter", return_value=0), patch("busca_local.avaliar_troca", wraps=avaliar_troca) as avaliar:
                funcao(grafo, arvore, float("inf"))
            self.assertTrue(avaliar.call_count)
            self.assertTrue(all(c.kwargs["instalador"] is instalador for c in avaliar.call_args_list))

    def test_prazo_esgotado_nao_avalia_e_preserva_original(self):
        grafo, arvore = criar_exemplo()
        for funcao in (variantes.fazer_busca_local_exata, variantes.fazer_busca_local_hibrida):
            dados = {}
            with patch("busca_local.perf_counter", return_value=10), patch.object(variantes, "perf_counter", return_value=10), patch("busca_local.avaliar_troca", side_effect=AssertionError("Não avaliar")):
                final = funcao(grafo, arvore, 10, dados)
            self.assertEqual(final, instalar_prensas(grafo, arvore))
            self.assertEqual(dados["motivo_encerramento"], "tempo")
            self.assertEqual(dados["trocas_validas_avaliadas"], 0)

    def test_esgotamento_apos_melhoria_guarda_melhor_e_finaliza_hibrida(self):
        grafo, arvore = criar_exemplo()
        for funcao in (variantes.fazer_busca_local_exata, variantes.fazer_busca_local_hibrida):
            relogio = Relogio()
            dados = {}

            def avaliar_lentamente(*args, **kwargs):
                resultado = avaliar_troca(*args, **kwargs)
                relogio.tempo = 2
                return resultado

            with patch("busca_local.perf_counter", side_effect=relogio), patch.object(variantes, "perf_counter", side_effect=relogio), patch("busca_local.avaliar_troca", side_effect=avaliar_lentamente):
                final = funcao(grafo, arvore, 1, dados)
            self.assertEqual(dados["trocas_validas_avaliadas"], 1)
            self.assertEqual(dados["trocas_aceitas"], 1)
            self.assertEqual(dados["motivo_encerramento"], "tempo")
            self.assertEqual(dados["excedente_prazo_segundos"], 1)
            self.assertEqual(calcular_custo(grafo, final), 13)
            self.assertEqual(final, instalar_prensas(grafo, final))

    def test_reserva_e_tempo_incluem_instalacao_final(self):
        grafo, arvore = criar_exemplo()
        relogio = Relogio()

        def instalar_com_tempo(*args, **kwargs):
            relogio.tempo += 0.1
            return instalar_prensas(*args, **kwargs)

        with patch.object(variantes, "perf_counter", side_effect=relogio), patch("busca_local.perf_counter", side_effect=relogio), patch.object(variantes, "instalar_prensas_numba", side_effect=instalar_com_tempo) as instalar, patch.object(variantes, "fazer_busca_local", wraps=variantes.fazer_busca_local) as buscar:
            dados = {}
            variantes.fazer_busca_local_hibrida(grafo, arvore, 10, dados)
        self.assertEqual(instalar.call_count, 2)
        self.assertAlmostEqual(buscar.call_args.args[2], 9.8)
        self.assertAlmostEqual(dados["tempo_total_segundos"], 0.2)
        self.assertAlmostEqual(dados["tempo_finalizacao_exata_segundos"], 0.1)


class TesteExperimentoVariantes(unittest.TestCase):
    def test_interrupcao_retomada_csvs_e_rejeicao_de_corrupcao(self):
        grafo, _ = criar_exemplo()
        executar_real = experimento.executar_variante
        chamadas = []

        def interromper(*args):
            chamadas.append(args)
            if len(chamadas) == 3:
                raise KeyboardInterrupt()
            return executar_real(*args)

        with TemporaryDirectory() as pasta, patch.object(experimento, "ler_grafo", return_value=grafo), patch.object(experimento, "aquecer_numba", return_value=0), patch("sys.stdout", new_callable=StringIO):
            argumentos = ["experimento_busca_local_variantes.py", "--resultados", pasta]
            with patch("sys.argv", argumentos), patch.object(experimento, "executar_variante", side_effect=interromper):
                with self.assertRaises(KeyboardInterrupt):
                    experimento.main()
            checkpoints = Path(pasta) / "execucoes_variantes_busca_local"
            self.assertEqual(len(list(checkpoints.glob("*.json"))), 2)
            conteudos = {p.name: p.read_bytes() for p in checkpoints.glob("*.json")}
            with patch("sys.argv", argumentos + ["--retomar"]), patch.object(experimento, "executar_variante", wraps=executar_real) as executar:
                experimento.main()
                self.assertEqual(executar.call_count, 46)
            for nome, conteudo in conteudos.items():
                self.assertEqual((checkpoints / nome).read_bytes(), conteudo)
            with (Path(pasta) / "variantes_busca_local_individuais.csv").open(encoding="utf-8", newline="") as arquivo:
                registros = list(csv.DictReader(arquivo))
            with (Path(pasta) / "variantes_busca_local_consolidados.csv").open(encoding="utf-8", newline="") as arquivo:
                resumos = list(csv.DictReader(arquivo))
            self.assertEqual(len(registros), 48)
            self.assertEqual(len(resumos), 16)
            self.assertEqual(len({r["id_execucao"] for r in registros}), 48)
            for r in registros:
                par = [p for p in registros if (p["instancia"], p["alpha"], p["semente"]) == (r["instancia"], r["alpha"], r["semente"])]
                self.assertEqual(len({p["assinatura_arvore_inicial"] for p in par}), 1)
                self.assertEqual(len({p["custo_inicial_exato"] for p in par}), 1)
                self.assertLessEqual(int(r["custo_final_exato"]), int(r["custo_inicial_exato"]))
            with patch("sys.argv", argumentos + ["--retomar"]), patch.object(experimento, "executar_variante", side_effect=AssertionError("Não repetir")):
                experimento.main()
            with patch("sys.argv", argumentos):
                with self.assertRaises(ValueError):
                    experimento.main()
            manifesto = Path(pasta) / "variantes_busca_local_lote.json"
            dados = json.loads(manifesto.read_text(encoding="utf-8"))
            dados["parametros"]["tempo_maximo"] = 99
            manifesto.write_text(json.dumps(dados), encoding="utf-8")
            with patch("sys.argv", argumentos + ["--retomar"]):
                with self.assertRaises(ValueError):
                    experimento.main()
            dados["parametros"]["tempo_maximo"] = 30.0
            manifesto.write_text(json.dumps(dados), encoding="utf-8")
            primeiro = next(checkpoints.glob("*.json"))
            pacote = json.loads(primeiro.read_text(encoding="utf-8"))
            pacote["dados"]["registro"]["custo_final_exato"] = -1
            primeiro.write_text(json.dumps(pacote), encoding="utf-8")
            with patch("sys.argv", argumentos + ["--retomar"]):
                with self.assertRaisesRegex(ValueError, "Checksum"):
                    experimento.main()


if __name__ == "__main__":
    unittest.main(verbosity=2)
