from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from hohotunchik.ast import build_frontend
from hohotunchik.ast.ll1 import LL1Parser
from hohotunchik.ast.read_grammar import read_grammar
from hohotunchik.ir.analysis import report
from hohotunchik.ir.lower import lower
from hohotunchik.ir.optimize import optimize
from hohotunchik.jvm import java_tool
from hohotunchik.lexer import build_lexer


PROGRAM = """
fact(n:int) returns r:int {
    if (n <= 1) r = 1; else r = n * fact(n - 1);
}
modified(a:int[]) returns b:int[] {
    b = a;
    b[0] = 7;
}
original(a:int[]) returns r:int {
    b = modified(a);
    r = a[0];
}
pair(n:int) returns lo:int, hi:int {
    hi = n + 1;
    lo = n - 1;
}
unpack(n:int) returns r:int {
    lo, hi = pair(n);
    r = lo + hi;
}
sum(n:int) returns r:int {
    r = 1 + 2 * 3;
    i = n;
    while (i > 0) { r = r + i; i = i - 1; }
}
divide(n:int) returns r:int {
    unused = 1 / n;
    r = 10;
}
bad_index(a:int[]) returns r:int {
    unused = a[-1];
    r = 10;
}
overflow() returns r:int { r = 2147483647 + 1; }
short_circuit() returns r:int {
    if (true or 1 / 0 > 0) r = 1; else r = 0;
}
"""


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
        ast, diagnostics = self.frontend.check(PROGRAM)
        self.assertEqual(diagnostics, [])
        functions = {function.name: function for function in lower(ast)}
        original = functions["sum"]
        optimized = optimize(original)
        before, after = report(original), report(optimized)
        self.assertLess(after["metrics"]["instructions"], before["metrics"]["instructions"])
        self.assertLess(after["metrics"]["temporaries"], before["metrics"]["temporaries"])
        self.assertTrue(any("while_test" in destination for edges in after["cfg"].values() for destination in edges))
        for temporary, neighbors in before["interference"].items():
            for neighbor in neighbors:
                self.assertNotEqual(before["colors"][temporary], before["colors"][neighbor])
        divisions = [item.op for block in optimize(functions["divide"]).blocks for item in block.instructions]
        self.assertIn("/", divisions)


class JvmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for executable in ("java", "javac"):
            try:
                result = subprocess.run([java_tool(executable), "-version"], capture_output=True)
            except FileNotFoundError as error:
                raise unittest.SkipTest("для JVM-тестов нужен JDK") from error
            if result.returncode:
                raise unittest.SkipTest("для JVM-тестов нужен JDK")

    def test_outputs_and_exceptions_match_before_and_after_optimization(self):
        cases = [
            ("fact", ["5"], "120"),
            ("modified", ["[3, 2]"], "[7, 2]"),
            ("original", ["[3, 2]"], "3"),
            ("pair", ["-2"], "[-3, -1]"),
            ("unpack", ["-2"], "-4"),
            ("sum", ["4"], "17"),
            ("overflow", [], "-2147483648"),
            ("short_circuit", [], "1"),
            ("divide", ["0"], "ArithmeticException"),
            ("bad_index", ["[1]"], "ArrayIndexOutOfBoundsException"),
        ]
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "program.funny"
            path.write_text(PROGRAM, encoding="utf-8")
            for flags in ([], ["--no-opt"]):
                for method, args, expected in cases:
                    with self.subTest(method=method, flags=flags):
                        command = [sys.executable, "-m", "hohotunchik", "run", *flags, str(path), method, *args]
                        result = subprocess.run(command, capture_output=True, text=True)
                        if expected.endswith("Exception"):
                            self.assertNotEqual(result.returncode, 0)
                            self.assertIn(expected, result.stderr)
                        else:
                            self.assertEqual(result.returncode, 0, result.stderr)
                            self.assertEqual(result.stdout.strip(), expected)
