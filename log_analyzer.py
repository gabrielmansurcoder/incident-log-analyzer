#!/usr/bin/env python3
"""Analisador simples de logs para documentação de incidentes.

Lê um arquivo de log em texto, classifica os eventos por nível
(erro, aviso, info), conta ocorrências, identifica o período coberto
e gera um resumo em Markdown. Usa somente a biblioteca padrão.

Formato de linha esperado (o componente entre colchetes é opcional):

    2026-01-15 08:30:12 [ERROR] [rede] Falha ao conectar em 192.0.2.10
    2026-01-15T08:31:00 [WARNING] [disco] Espaço livre abaixo de 15%
    2026-01-15 08:32:45 [INFO] [servico] Serviço iniciado

Linhas fora desse formato são contadas como não reconhecidas, sem
interromper a leitura.

Códigos de saída:
    0  resumo gerado
    1  arquivo não encontrado, ilegível ou sem nenhuma linha reconhecida
    2  erro de uso ou de validação dos argumentos
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

EXIT_OK = 0
EXIT_INPUT_ERROR = 1
EXIT_USAGE = 2

# Nível registrado no log -> classificação usada no resumo.
LEVEL_MAP = {
    "ERROR": "erro",
    "ERR": "erro",
    "CRITICAL": "erro",
    "CRIT": "erro",
    "FATAL": "erro",
    "WARNING": "aviso",
    "WARN": "aviso",
    "INFO": "info",
    "DEBUG": "info",
}

_LINE_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})[ T]"
    r"(?P<time>\d{2}:\d{2}:\d{2})"
    r"(?:\.\d+)?\s+"
    r"\[(?P<level>[A-Za-z]+)\]\s*"
    r"(?:\[(?P<component>[^\]]+)\]\s*)?"
    r"(?P<message>.*)$"
)


@dataclass
class Event:
    timestamp: datetime
    level: str          # nível como aparece no log, em maiúsculas
    category: str       # erro, aviso, info ou outro
    component: str      # componente/serviço, ou "geral"
    message: str


@dataclass
class Summary:
    total_lines: int = 0
    recognized: int = 0
    unrecognized: int = 0
    by_category: Counter = field(default_factory=Counter)
    by_component: Counter = field(default_factory=Counter)
    by_hour: Counter = field(default_factory=Counter)
    top_messages: list = field(default_factory=list)
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    errors: list = field(default_factory=list)


def parse_line(line: str) -> Event | None:
    """Interpreta uma linha de log. Devolve None se não reconhecer."""
    match = _LINE_RE.match(line.strip())
    if not match:
        return None
    try:
        timestamp = datetime.strptime(
            f"{match.group('date')} {match.group('time')}",
            "%Y-%m-%d %H:%M:%S",
        )
    except ValueError:
        return None
    level = match.group("level").upper()
    return Event(
        timestamp=timestamp,
        level=level,
        category=LEVEL_MAP.get(level, "outro"),
        component=(match.group("component") or "geral").strip() or "geral",
        message=match.group("message").strip(),
    )


def parse_log(lines) -> tuple[list[Event], int]:
    """Devolve (eventos reconhecidos, quantidade de linhas ignoradas).

    Linhas em branco são ignoradas sem contar como não reconhecidas.
    """
    events: list[Event] = []
    unrecognized = 0
    for line in lines:
        if not line.strip():
            continue
        event = parse_line(line)
        if event is None:
            unrecognized += 1
        else:
            events.append(event)
    return events, unrecognized


def summarize(events: list[Event], unrecognized: int = 0,
              top_limit: int = 5, error_limit: int = 20) -> Summary:
    summary = Summary(
        total_lines=len(events) + unrecognized,
        recognized=len(events),
        unrecognized=unrecognized,
    )
    if not events:
        return summary
    summary.by_category = Counter(event.category for event in events)
    summary.by_component = Counter(event.component for event in events)
    summary.by_hour = Counter(
        event.timestamp.strftime("%Y-%m-%d %H:00") for event in events
    )
    summary.top_messages = Counter(
        event.message for event in events
    ).most_common(top_limit)
    timestamps = [event.timestamp for event in events]
    summary.first_seen = min(timestamps)
    summary.last_seen = max(timestamps)
    summary.errors = [e for e in events if e.category == "erro"][:error_limit]
    return summary


def _fmt_ts(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else "-"


def render_markdown(summary: Summary, source_name: str) -> str:
    lines = [
        "# Resumo de incidente",
        "",
        f"- Arquivo analisado: `{source_name}`",
        f"- Período: {_fmt_ts(summary.first_seen)} a "
        f"{_fmt_ts(summary.last_seen)}",
        f"- Linhas analisadas: {summary.total_lines} "
        f"({summary.recognized} reconhecidas, "
        f"{summary.unrecognized} não reconhecidas)",
        "",
        "## Eventos por classificação",
        "",
        "| Classificação | Quantidade |",
        "| --- | ---: |",
    ]
    for category in ("erro", "aviso", "info", "outro"):
        lines.append(f"| {category} | {summary.by_category.get(category, 0)} |")

    lines += ["", "## Eventos por componente", "",
              "| Componente | Quantidade |", "| --- | ---: |"]
    for component, count in summary.by_component.most_common():
        lines.append(f"| {component} | {count} |")

    lines += ["", "## Eventos por hora", "",
              "| Hora | Quantidade |", "| --- | ---: |"]
    for hour in sorted(summary.by_hour):
        lines.append(f"| {hour} | {summary.by_hour[hour]} |")

    lines += ["", "## Mensagens mais frequentes", ""]
    if summary.top_messages:
        for message, count in summary.top_messages:
            lines.append(f"- ({count}x) {message}")
    else:
        lines.append("- Nenhuma mensagem registrada.")

    lines += ["", "## Primeiros erros registrados", ""]
    if summary.errors:
        for event in summary.errors:
            lines.append(
                f"- {_fmt_ts(event.timestamp)} [{event.component}] "
                f"{event.message}"
            )
    else:
        lines.append("- Nenhum erro registrado no período.")

    lines += [
        "",
        "## Observações",
        "",
        "Resumo gerado automaticamente a partir do arquivo de log. "
        "A causa do incidente e as ações tomadas devem ser registradas "
        "manualmente por quem acompanhou o atendimento.",
        "",
    ]
    return "\n".join(lines)


def summary_to_dict(summary: Summary, source_name: str) -> dict:
    return {
        "source": source_name,
        "total_lines": summary.total_lines,
        "recognized": summary.recognized,
        "unrecognized": summary.unrecognized,
        "first_seen": _fmt_ts(summary.first_seen) if summary.first_seen else None,
        "last_seen": _fmt_ts(summary.last_seen) if summary.last_seen else None,
        "by_category": dict(summary.by_category),
        "by_component": dict(summary.by_component),
        "by_hour": dict(sorted(summary.by_hour.items())),
        "top_messages": [
            {"message": message, "count": count}
            for message, count in summary.top_messages
        ],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="log_analyzer",
        description="Classifica eventos de um log e gera um resumo "
                    "em Markdown para documentação de incidente.",
    )
    parser.add_argument("logfile", help="caminho do arquivo de log")
    parser.add_argument("-o", "--output",
                        help="arquivo Markdown de saída "
                             "(sem esta opção, imprime na tela)")
    parser.add_argument("--json", action="store_true",
                        help="imprime os números do resumo em JSON "
                             "em vez do Markdown")
    parser.add_argument("--top", type=int, default=5,
                        help="quantidade de mensagens mais frequentes "
                             "(padrão: 5)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.top < 1:
        print("erro de validação: --top deve ser maior que 0",
              file=sys.stderr)
        return EXIT_USAGE

    path = Path(args.logfile)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"erro ao ler o arquivo: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    events, unrecognized = parse_log(text.splitlines())
    if not events:
        print("nenhuma linha reconhecida no formato esperado",
              file=sys.stderr)
        return EXIT_INPUT_ERROR

    summary = summarize(events, unrecognized=unrecognized,
                        top_limit=args.top)

    if args.json:
        print(json.dumps(summary_to_dict(summary, path.name),
                         ensure_ascii=False, indent=2))
        return EXIT_OK

    markdown = render_markdown(summary, path.name)
    if args.output:
        try:
            Path(args.output).write_text(markdown, encoding="utf-8")
        except OSError as exc:
            print(f"erro ao gravar o resumo: {exc}", file=sys.stderr)
            return EXIT_INPUT_ERROR
        print(f"resumo gravado em {args.output}")
    else:
        print(markdown)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
