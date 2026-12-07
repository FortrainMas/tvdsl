from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from hohotunchik.ast import build_frontend
from hohotunchik.ast.ll1 import LL1Parser
from hohotunchik.ast.read_grammar import read_grammar
from hohotunchik.ir.analysis import report
from hohotunchik.ir.lower import lower
from hohotunchik.ir.optimize import optimize
from hohotunchik.lexer import build_lexer


PROJECT = Path(__file__).with_name("fixtures") / "project"


class FrontendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frontend = build_frontend()

    def test_longest_match_and_positions(self):
        tokens, diagnostics = self.frontend.lexer.tokenize("if ifx <= 10 // заметка\n x=01;")
        self.assertEqual(
            [(token.kind, token.text, token.line, token.col) for token in tokens[:5]],
            [
                ("KW_IF", "if", 1, 1),
                ("IDENT", "ifx", 1, 4),
                ("LE", "<=", 1, 8),
                ("INT", "10", 1, 11),
                ("IDENT", "x", 2, 2),
            ],
        )
        self.assertEqual([str(error) for error in diagnostics], ["2:4: integer literal with a leading zero: '01'"])

    def test_grammar_controls_prediction(self):
        lexer = build_lexer()
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "rules.txt"
            path.write_text("start = INT EOF\n", encoding="utf-8")
            parser = LL1Parser(read_grammar(path), lexer.labels, object())
            self.assertFalse(parser.parse(lexer.tokenize("12")[0])[1])
            path.write_text("start = IDENT EOF\n", encoding="utf-8")
            parser = LL1Parser(read_grammar(path), lexer.labels, object())
            self.assertTrue(parser.parse(lexer.tokenize("12")[0])[1])
            self.assertFalse(parser.parse(lexer.tokenize("x")[0])[1])
            path.write_text("start = INT EOF\nstart = INT IDENT\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"LL\(1\) conflict"):
                read_grammar(path)

    def test_precedence_types_and_nearest_else(self):
        ast, diagnostics = self.frontend.check(
            "f() returns r:int { r = 1 + 2 * 3; if (true) if (false) r = 0; else r = 2; }"
        )
        self.assertEqual(diagnostics, [])
        assignment, statement = ast["items"][0]["body"]["body"]
        expression = assignment["value"]
        self.assertEqual((expression["op"], expression["right"]["op"], expression["type"]), ("+", "*", "int"))
        self.assertIsNone(statement["else"])
        self.assertIsNotNone(statement["then"]["else"])

    def test_syntax_and_semantic_diagnostics(self):
        _, syntax = self.frontend.parse("main() returns r:int { r = 1\n}")
        self.assertEqual((syntax[0].line, syntax[0].col), (2, 1))
        self.assertIn("';'", syntax[0].message)
        _, semantic = self.frontend.check("main(a:int) returns r:int { a = 1; r = unknown; }")
        self.assertEqual(len(semantic), 2)
        self.assertIn("parameter a is read-only", semantic[0].message)
        self.assertIn("name unknown is undeclared", semantic[1].message)

    def test_ir_analysis_and_optimization(self):
        source = (PROJECT / "control_flow.funny").read_text(encoding="utf-8")
        ast, diagnostics = self.frontend.check(source)
        self.assertEqual(diagnostics, [])
        original = next(function for function in lower(ast) if function.name == "sum")
        optimized = optimize(original)
        before, after = report(original), report(optimized)
        self.assertLess(after["metrics"]["instructions"], before["metrics"]["instructions"])
        self.assertLess(after["metrics"]["temporaries"], before["metrics"]["temporaries"])
        self.assertTrue(any("while_test" in destination for edges in after["cfg"].values() for destination in edges))
        for temporary, neighbors in before["interference"].items():
            for neighbor in neighbors:
                self.assertNotEqual(before["colors"][temporary], before["colors"][neighbor])
