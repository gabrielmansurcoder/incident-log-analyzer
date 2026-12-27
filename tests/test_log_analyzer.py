"""Testes do analisador de logs, com dados fictícios."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import log_analyzer

SAMPLE = """\
2026-01-15 08:30:12 [INFO] [servico] Serviço iniciado
2026-01-15 08:31:05 [WARNING] [rede] Latência alta para 192.0.2.10
2026-01-15 08:32:40 [ERROR] [rede] Falha ao conectar em 192.0.2.10
2026-01-15 09:05:10 [ERROR] [rede] Falha ao conectar em 192.0.2.10
2026-01-15T09:10:00 [INFO] Verificação concluída
linha fora do formato esperado

2026-01-15 09:12:00 [DEBUG] [servico] Detalhe de depuração
"""


class ParseLineTest(unittest.TestCase):
    def test_parse_full_line(self):
        event = log_analyzer.parse_line(
            "2026-01-15 08:32:40 [ERROR] [rede] "
            "Falha ao conectar em 192.0.2.10")
        self.assertIsNotNone(event)
        self.assertEqual(event.category, "erro")
        self.assertEqual(event.component, "rede")
        self.assertEqual(event.timestamp.hour, 8)
        self.assertIn("192.0.2.10", event.message)

    def test_parse_without_component_defaults_to_geral(self):
        event = log_analyzer.parse_line(
            "2026-01-15T09:10:00 [INFO] Verificação concluída")
        self.assertEqual(event.category, "info")
        self.assertEqual(event.component, "geral")

    def test_level_mapping(self):
        cases = {"ERROR": "erro", "CRITICAL": "erro", "WARN": "aviso",
                 "WARNING": "aviso", "INFO": "info", "DEBUG": "info",
                 "TRACE": "outro"}
        for level, category in cases.items():
            event = log_analyzer.parse_line(
                f"2026-01-15 08:00:00 [{level}] mensagem")
            self.assertEqual(event.category, category, level)

    def test_unrecognized_lines(self):
        self.assertIsNone(log_analyzer.parse_line("texto qualquer"))
        self.assertIsNone(log_analyzer.parse_line(
            "15/01/2026 08:00 [ERROR] data em outro formato"))
        self.assertIsNone(log_analyzer.parse_line(
            "2026-13-40 08:00:00 [ERROR] data inválida"))


class SummarizeTest(unittest.TestCase):
    def setUp(self):
        self.events, self.unrecognized = log_analyzer.parse_log(
            SAMPLE.splitlines())
        self.summary = log_analyzer.summarize(
            self.events, unrecognized=self.unrecognized)

    def test_counts(self):
        self.assertEqual(self.summary.recognized, 6)
        self.assertEqual(self.summary.unrecognized, 1)
        self.assertEqual(self.summary.by_category["erro"], 2)
        self.assertEqual(self.summary.by_category["aviso"], 1)
        self.assertEqual(self.summary.by_category["info"], 3)
        self.assertEqual(self.summary.by_component["rede"], 3)

    def test_period_and_hours(self):
        self.assertEqual(
            self.summary.first_seen.strftime("%H:%M:%S"), "08:30:12")
        self.assertEqual(
            self.summary.last_seen.strftime("%H:%M:%S"), "09:12:00")
        self.assertEqual(self.summary.by_hour["2026-01-15 08:00"], 3)
        self.assertEqual(self.summary.by_hour["2026-01-15 09:00"], 3)

    def test_top_messages_and_errors(self):
        message, count = self.summary.top_messages[0]
        self.assertEqual(count, 2)
        self.assertIn("Falha ao conectar", message)
        self.assertEqual(len(self.summary.errors), 2)

    def test_markdown_content(self):
        markdown = log_analyzer.render_markdown(
            self.summary, "exemplo.log")
        self.assertIn("# Resumo de incidente", markdown)
        self.assertIn("| erro | 2 |", markdown)
        self.assertIn("exemplo.log", markdown)
        self.assertIn("Falha ao conectar em 192.0.2.10", markdown)


class MainTest(unittest.TestCase):
    def test_main_writes_markdown_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "exemplo.log"
            out_path = Path(tmp) / "resumo.md"
            log_path.write_text(SAMPLE, encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                code = log_analyzer.main(
                    [str(log_path), "-o", str(out_path)])
            self.assertEqual(code, log_analyzer.EXIT_OK)
            self.assertIn("Resumo de incidente",
                          out_path.read_text(encoding="utf-8"))

    def test_main_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "exemplo.log"
            log_path.write_text(SAMPLE, encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                code = log_analyzer.main([str(log_path), "--json"])
            self.assertEqual(code, log_analyzer.EXIT_OK)
            data = json.loads(output.getvalue())
            self.assertEqual(data["by_category"]["erro"], 2)

    def test_main_missing_file(self):
        with redirect_stderr(io.StringIO()):
            code = log_analyzer.main(["arquivo-que-nao-existe.log"])
        self.assertEqual(code, log_analyzer.EXIT_INPUT_ERROR)

    def test_main_no_recognized_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "vazio.log"
            log_path.write_text("nada no formato\n", encoding="utf-8")
            with redirect_stderr(io.StringIO()):
                code = log_analyzer.main([str(log_path)])
            self.assertEqual(code, log_analyzer.EXIT_INPUT_ERROR)


if __name__ == "__main__":
    unittest.main()
