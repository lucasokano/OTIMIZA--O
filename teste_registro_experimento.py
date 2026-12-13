"""Testa concorrência, interrupções, checkpoints e retomada sem repetir execuções."""

import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import experimento_busca_local as experimento
from registro_experimento import (
    bloquear_experimento, carregar_execucoes, salvar_csv, salvar_execucao,
)
from teste_first_improvement import criar_exemplo


class TesteRegistroAtomico(unittest.TestCase):
    def criar_registro(self):
        grafo, _ = criar_exemplo()
        registro, historico = experimento.executar_configuracao(("artificial", grafo, 0, 0, 30))
        registro["processos_experimento"] = 1
        return registro, historico

    def test_registro_e_historico_juntos_e_sem_duplicatas(self):
        registro, historico = self.criar_registro()
        with TemporaryDirectory() as pasta:
            pasta = Path(pasta)
            salvar_execucao(pasta, registro, historico)
            esperado = (pasta / f"{registro['id_execucao']}.json").read_bytes()
            with self.assertRaisesRegex(ValueError, "já registrada"):
                salvar_execucao(pasta, registro, historico)
            self.assertEqual((pasta / f"{registro['id_execucao']}.json").read_bytes(), esperado)
            self.assertEqual(carregar_execucoes(pasta), {registro["id_execucao"]: (registro, historico)})
            (pasta / ".escrita_interrompida.tmp").write_text("JSON incompleto", encoding="utf-8")
            self.assertEqual(len(carregar_execucoes(pasta)), 1)

    def test_interrupcao_de_escrita_nao_publica_checkpoint_parcial(self):
        registro, historico = self.criar_registro()
        with TemporaryDirectory() as pasta:
            pasta = Path(pasta)
            with patch("registro_experimento.os.replace", side_effect=OSError("Interrupção simulada")):
                with self.assertRaises(OSError):
                    salvar_execucao(pasta, registro, historico)
            self.assertEqual(carregar_execucoes(pasta), {})
            self.assertEqual(list(pasta.iterdir()), [])

    def test_interrupcao_na_exportacao_preserva_csv_anterior(self):
        with TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "teste.csv"
            salvar_csv(caminho, ["valor"], [{"valor": "anterior"}])
            original = caminho.read_bytes()
            with patch("registro_experimento.os.replace", side_effect=OSError("Falha simulada")):
                with self.assertRaises(OSError):
                    salvar_csv(caminho, ["valor"], [{"valor": "novo"}])
            self.assertEqual(caminho.read_bytes(), original)

    def test_rejeita_historico_incompleto(self):
        registro, historico = self.criar_registro()
        with TemporaryDirectory() as pasta:
            with self.assertRaises(ValueError):
                salvar_execucao(Path(pasta), registro, historico[:-1])
            self.assertEqual(carregar_execucoes(Path(pasta)), {})

    def test_rejeita_checkpoint_corrompido(self):
        with TemporaryDirectory() as pasta:
            pasta = Path(pasta)
            (pasta / "teste.json").write_text('{"registro":', encoding="utf-8")
            with self.assertRaises(json.JSONDecodeError):
                carregar_execucoes(pasta)


class TesteBloqueio(unittest.TestCase):
    def test_bloqueia_outro_processo_e_libera_ao_final(self):
        codigo = "from pathlib import Path\nimport sys\nfrom registro_experimento import bloquear_experimento\nwith bloquear_experimento(Path(sys.argv[1])):\n    print('adquirido')\n"
        with TemporaryDirectory() as pasta:
            comando = [sys.executable, "-c", codigo, pasta]
            with bloquear_experimento(Path(pasta)):
                resultado = subprocess.run(comando, capture_output=True, text=True, timeout=20)
                self.assertNotEqual(resultado.returncode, 0)
                self.assertIn("ativo", resultado.stderr)
            resultado = subprocess.run(comando, capture_output=True, text=True, timeout=20)
            self.assertEqual(resultado.returncode, 0, resultado.stderr)

    def test_libera_bloqueio_apos_encerramento_forcado_do_processo(self):
        codigo = "from pathlib import Path\nimport sys\nfrom registro_experimento import bloquear_experimento\nwith bloquear_experimento(Path(sys.argv[1])):\n    print('PRONTO', flush=True)\n    sys.stdin.readline()\n"
        with TemporaryDirectory() as pasta:
            processo = subprocess.Popen(
                [sys.executable, "-c", codigo, pasta], stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            try:
                self.assertEqual(processo.stdout.readline().strip(), "PRONTO")
                with self.assertRaises(RuntimeError):
                    with bloquear_experimento(Path(pasta)):
                        pass
                processo.terminate()
                processo.wait(timeout=20)
                with bloquear_experimento(Path(pasta)):
                    pass  # Nenhuma remoção manual do arquivo de lock é necessária.
            finally:
                if processo.poll() is None:
                    processo.terminate()
                    processo.wait(timeout=20)
                processo.stdin.close()
                processo.stdout.close()
                processo.stderr.close()


class TesteRetomada(unittest.TestCase):
    def executar_main(self, pasta, grafo, opcoes=()):
        with (
            patch("sys.argv", ["experimento_busca_local.py", *opcoes]),
            patch("sys.stdout"),
            patch.object(experimento, "__file__", str(pasta / "experimento_busca_local.py")),
            patch.object(experimento, "ler_grafo", return_value=grafo),
        ):
            experimento.main()

    def ler_csv(self, pasta, nome):
        with (pasta / "resultados" / nome).open(encoding="utf-8", newline="") as arquivo:
            return list(csv.DictReader(arquivo))

    def test_falha_de_exportacao_fecha_tarefas_antes_de_liberar_bloqueio(self):
        grafo, _ = criar_exemplo()
        exportar_original = experimento.exportar_resultados
        encerrado = []
        with TemporaryDirectory() as pasta:
            pasta = Path(pasta)

            def executar(configuracoes, processos):
                try:
                    yield experimento.executar_configuracao(configuracoes[0])
                finally:
                    with self.assertRaises(RuntimeError):
                        with bloquear_experimento(pasta / "resultados"):
                            pass
                    encerrado.append(True)

            def exportar(resultados, execucoes, processos):
                exportar_original(resultados, execucoes, processos)
                if execucoes:
                    raise OSError("Exportação interrompida")

            with (
                patch.object(experimento, "executar_configuracoes", side_effect=executar),
                patch.object(experimento, "exportar_resultados", side_effect=exportar),
            ):
                with self.assertRaisesRegex(OSError, "Exportação interrompida"):
                    self.executar_main(pasta, grafo)
            self.assertEqual(encerrado, [True])
            with bloquear_experimento(pasta / "resultados"):
                pass
            self.assertEqual(len(list((pasta / "resultados/execucoes_busca_local").glob("*/execucoes/*.json"))), 1)

    def test_retomada_so_executa_pendentes_e_reconstroi_csvs(self):
        grafo, _ = criar_exemplo()
        executor_original = experimento.executar_configuracoes

        def interromper(configuracoes, processos):
            for configuracao in configuracoes[:2]:
                yield experimento.executar_configuracao(configuracao)
            raise RuntimeError("Interrupção simulada")

        with TemporaryDirectory() as pasta:
            pasta = Path(pasta)
            with patch.object(experimento, "executar_configuracoes", side_effect=interromper):
                with self.assertRaisesRegex(RuntimeError, "Interrupção simulada"):
                    self.executar_main(pasta, grafo)
            manifesto = json.loads((pasta / "resultados/busca_local_lote_atual.json").read_text(encoding="utf-8"))
            checkpoints = pasta / "resultados" / manifesto["pasta_lote"] / "execucoes"
            antes = {p.name: p.read_bytes() for p in checkpoints.glob("*.json")}
            self.assertEqual(len(antes), 2)
            self.assertEqual(manifesto["situacao"], "interrompido")
            self.assertEqual(len(self.ler_csv(pasta, "busca_local_individuais.csv")), 2)
            with patch.object(experimento, "executar_configuracoes", wraps=executor_original) as executar:
                self.executar_main(pasta, grafo, ["--retomar"])
                self.assertEqual(len(executar.call_args.args[0]), 70)
            self.assertEqual({p.name: p.read_bytes() for p in checkpoints.glob("*.json") if p.name in antes}, antes)
            self.assertEqual(len(list(checkpoints.glob("*.json"))), 72)
            registros = self.ler_csv(pasta, "busca_local_individuais.csv")
            self.assertEqual(len(registros), 72)
            self.assertEqual(len({r["id_execucao"] for r in registros}), 72)
            self.assertEqual(len(self.ler_csv(pasta, "busca_local_consolidados.csv")), 24)
            nomes = [f"busca_local_{nome}.csv" for nome in ("individuais", "consolidados", "evolucao")]
            corretos = {nome: (pasta / "resultados" / nome).read_bytes() for nome in nomes}
            (pasta / "resultados/busca_local_evolucao.csv").write_text("Exportação interrompida", encoding="utf-8")
            with patch.object(experimento, "executar_configuracoes", side_effect=AssertionError("Não executar novamente")):
                self.executar_main(pasta, grafo, ["--retomar"])
            self.assertEqual({nome: (pasta / "resultados" / nome).read_bytes() for nome in nomes}, corretos)

    def test_nao_sobrescreve_sem_autorizacao_e_nao_mistura_processos(self):
        grafo, _ = criar_exemplo()
        with TemporaryDirectory() as pasta:
            pasta = Path(pasta)
            self.executar_main(pasta, grafo)
            with self.assertRaisesRegex(ValueError, "--retomar"):
                self.executar_main(pasta, grafo)
            with self.assertRaisesRegex(ValueError, "diferem"):
                self.executar_main(pasta, grafo, ["--retomar", "--processos", "2"])
            caminho = pasta / "resultados/busca_local_individuais.csv"
            original = caminho.read_bytes()
            self.executar_main(pasta, grafo, ["--novo"])
            arquivos = list((pasta / "resultados/arquivo_busca_local").glob("*/busca_local_individuais.csv"))
            self.assertEqual(len(arquivos), 1)
            self.assertEqual(arquivos[0].read_bytes(), original)
            manifesto = json.loads((pasta / "resultados/busca_local_lote_atual.json").read_text(encoding="utf-8"))
            self.assertEqual(manifesto["concluidas"], 72)


if __name__ == "__main__":
    unittest.main(verbosity=2)
