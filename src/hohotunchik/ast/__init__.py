from pathlib import Path

from ..lexer import Diagnostic, Lexer, build_lexer
from .build_ast import AstBuilder, ProgramAST
from .ll1 import LL1Parser
from .read_grammar import DEFAULT_GRAMMAR, read_grammar
from .type_checker import TypeChecker


class Frontend:
    def __init__(self, lexer: Lexer, parser: LL1Parser[ProgramAST]) -> None:
        self.lexer = lexer
        self.parser = parser

    def parse(self, text: str) -> tuple[ProgramAST | None, list[Diagnostic]]:
        tokens, diagnostics = self.lexer.tokenize(text)
        if tokens[0].kind == "EOF":
            diagnostics.append(Diagnostic(1, 1, "empty program has no functions"))
            return {"node": "program", "items": []}, sorted(set(diagnostics))
        ast, syntax_errors = self.parser.parse(tokens)
        return ast, sorted(set(diagnostics + syntax_errors))

    def check(self, text: str) -> tuple[ProgramAST | None, list[Diagnostic]]:
        ast, diagnostics = self.parse(text)
        if ast is None or diagnostics:
            return ast, diagnostics
        checker = TypeChecker()
        checker.program(ast)
        return ast, sorted(set(checker.errors))


def build_frontend(lexer: Lexer | None = None, grammar_path: str | Path = DEFAULT_GRAMMAR) -> Frontend:
    if lexer is None:
        lexer = build_lexer()
    grammar = read_grammar(grammar_path, terminals=lexer.labels)
    parser = LL1Parser[ProgramAST](grammar, lexer.labels, AstBuilder())
    return Frontend(lexer, parser)
