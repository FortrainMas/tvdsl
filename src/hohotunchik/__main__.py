import argparse
import json
from pathlib import Path
import sys
import unittest

from .ast import build_frontend
from .ir.lower import lower
from .ir.report import ir_report, render_report
from .lexer import build_lexer


def command_line():
    parser = argparse.ArgumentParser(prog="hohotunchik", description="Построение и оптимизация IR для Funny")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, description):
        subparser = commands.add_parser(name, help=description)
        subparser.add_argument("source", type=Path, help="исходник Funny")
        return subparser

    command("lex", "напечатать токены с позициями")
    command("parse", "напечатать AST")
    command("check", "напечатать AST с типами")
    ir = command("ir", "напечатать IR, CFG, живость и раскраску")
    ir.add_argument("--no-opt", action="store_true", help="показать только IR до оптимизаций")
    return parser


def print_diagnostics(path, diagnostics):
    for diagnostic in diagnostics:
        print(f"{path}:{diagnostic}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    return run_command(command_line().parse_args(argv))


def ir_builder(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ir-builder", description="Show Funny IR and analysis before and after optimization")
    parser.add_argument("source", type=Path, help="Funny source file")
    parser.add_argument("--no-opt", action="store_true", help="show only the unoptimized IR")
    parser.set_defaults(command="ir")
    return run_command(parser.parse_args(argv), text_ir=True)


def hw4_tests() -> int:
    tests_dir = Path(__file__).resolve().parents[2] / "tests"
    if not (tests_dir / "test_ir.py").is_file():
        print("hw4-tests: run from the HW4 source checkout", file=sys.stderr)
        return 1
    suite = unittest.defaultTestLoader.discover(str(tests_dir), pattern="test_ir*.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return int(not result.wasSuccessful())


def run_command(args: argparse.Namespace, *, text_ir: bool = False) -> int:
    try:
        text = args.source.read_text(encoding="utf-8")
        if args.command == "lex":
            tokens, diagnostics = build_lexer().tokenize(text)
            for token in tokens:
                print(f"{token.line}:{token.col}\t{token.kind:10} {token.text!r}")
            print_diagnostics(args.source, diagnostics)
            return int(bool(diagnostics))

        frontend = build_frontend()
        ast, diagnostics = frontend.parse(text) if args.command == "parse" else frontend.check(text)
        if diagnostics:
            print_diagnostics(args.source, diagnostics)
            return 1
        if args.command in ("parse", "check"):
            print(json.dumps(ast, ensure_ascii=False, indent=2))
            return 0

        assert ast is not None
        report = ir_report(lower(ast), include_optimized=not args.no_opt)
        if text_ir:
            print(render_report(report), end="")
        else:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as error:
        command = "ir-builder" if text_ir else "hohotunchik"
        print(f"{command}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
