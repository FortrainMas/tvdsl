import json
from pathlib import Path
import unittest

from hohotunchik.ast import build_frontend
from hohotunchik.lexer import DEFAULT_RULES, Lexer
from hohotunchik.lexer.builder import build_dfa, read_rules


FIXTURES = Path(__file__).with_name("fixtures")


def raw_token_kinds(lexer, source):
    kinds = []
    position = 0
    while position < len(source):
        kind, position = lexer.longest_match(source, position)
        if kind not in ("WS", "COMMENT"):
            kinds.append(kind)
    return " ".join(kinds)


class HomeworkExamplesTests(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.frontend = build_frontend()
        rules = read_rules(DEFAULT_RULES)
        cls.unminimized_lexer = Lexer(build_dfa(rules), cls.frontend.lexer.labels)

    def check_dfa_corpus(self, filename):
        cases = json.loads((FIXTURES / "hw1" / filename).read_text(encoding="utf-8"))
        self.assertTrue(cases)
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(raw_token_kinds(self.unminimized_lexer, source), expected)
                self.assertEqual(raw_token_kinds(self.frontend.lexer, source), expected)

    def test_hw1_token_corpus(self):
        self.check_dfa_corpus("tests.json")

    def test_hw1_alphabet(self):
        self.check_dfa_corpus("alphabet.json")

    def test_project_lexer_tokens_and_diagnostics(self):
        cases = [
            ("", [], []),
            ("12abc", ["INT", "IDENT"], []),
            ("else if elseif", ["KW_ELSE", "KW_IF", "IDENT"], []),
            ("a<=b>=c==d!=e", ["IDENT", "LE", "IDENT", "GE", "IDENT", "EQ", "IDENT", "NE", "IDENT"], []),
            ("a // b\r\nc", ["IDENT", "IDENT"], []),
            ("a / b // c / d", ["IDENT", "SLASH", "IDENT"], []),
            ("a → b", ["IDENT", "ARROW", "IDENT"], []),
            ("// é", [], []),
            ("01", ["INT"], ["1:1: integer literal with a leading zero: '01'"]),
            ("foo @ 42", ["IDENT", "INT"], ["1:5: unrecognized character '@'"]),
        ]
        for source, kinds, messages in cases:
            with self.subTest(source=source):
                tokens, diagnostics = self.frontend.lexer.tokenize(source)
                self.assertEqual([token.kind for token in tokens], [*kinds, "EOF"])
                self.assertEqual([str(diagnostic) for diagnostic in diagnostics], messages)

    def check_program_corpus(self, homework, analyze):
        directory = FIXTURES / homework
        cases = sorted(directory.glob("*/*.funny"))
        self.assertTrue(cases)
        for path in cases:
            with self.subTest(program=path.relative_to(directory)):
                ast, diagnostics = analyze(path.read_text(encoding="utf-8"))
                if path.parent.name == "good":
                    expected = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
                    self.assertEqual(diagnostics, [])
                    self.assertEqual(ast, expected)
                else:
                    expected = path.with_suffix(".txt").read_text(encoding="utf-8").splitlines()
                    self.assertTrue(expected)
                    self.assertEqual([str(diagnostic) for diagnostic in diagnostics], expected)

    def test_hw2_program_corpus(self):
        self.check_program_corpus("hw2", self.frontend.parse)

    def test_hw3_program_corpus(self):
        self.check_program_corpus("hw3", self.frontend.check)
