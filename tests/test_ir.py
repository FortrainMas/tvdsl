from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from textwrap import dedent
import unittest
from unittest.mock import patch

from ir_execution import execute

from hohotunchik.__main__ import ir_builder
from hohotunchik.ast import ProgramAST, build_frontend
from hohotunchik.ir.analysis import color, interference, liveness, report
from hohotunchik.ir.lower import lower
from hohotunchik.ir.model import BasicBlock, Function, Instruction
from hohotunchik.ir.optimize import optimize


SHOWCASE = Path(__file__).with_name("fixtures") / "hw4" / "optimization_showcase.funny"


class LoweringTests(unittest.TestCase):
    def test_nested_expression_emits_children_before_parent(self):
        # Typed AST for main() returns r:int { r = 1 + 2 * 3; }
        ast: ProgramAST = {
            "node": "program",
            "items": [
                {
                    "node": "function",
                    "name": "main",
                    "params": [],
                    "returns": [{"name": "r", "type": "int"}],
                    "locals": [],
                    "body": {
                        "node": "assign",
                        "targets": ["r"],
                        "value": {
                            "node": "binop",
                            "op": "+",
                            "type": "int",
                            "left": {"node": "int", "value": 1, "type": "int"},
                            "right": {
                                "node": "binop",
                                "op": "*",
                                "type": "int",
                                "left": {"node": "int", "value": 2, "type": "int"},
                                "right": {"node": "int", "value": 3, "type": "int"},
                            },
                        },
                    },
                },
            ],
        }
        expected = Function(
            name="main",
            params=(),
            returns=("r",),
            types={"r": "int", "%1": "int", "%2": "int"},
            blocks=[
                BasicBlock("entry", [
                    Instruction("*", "%2", (2, 3)),
                    Instruction("+", "%1", (1, "%2")),
                    Instruction("move", "r", ("%1",)),
                    Instruction("return", operands=("r",)),
                ]),
            ],
        )
        self.assertEqual(lower(ast), [expected])


class AnalysisTests(unittest.TestCase):
    def test_loop_liveness_interference_and_coloring(self):
        function = Function(
            name="loop",
            params=("n",),
            returns=("r",),
            types={"n": "int", "r": "int", "%1": "int", "%2": "bool", "%3": "int"},
            blocks=[
                BasicBlock("entry", [
                    Instruction("move", "%1", ("n",)),
                    Instruction("move", "%3", (7,)),
                    Instruction("jump", targets=("test",)),
                ]),
                BasicBlock("test", [
                    Instruction(">", "%2", ("%1", 0)),
                    Instruction("branch", operands=("%2",), targets=("body", "exit")),
                ]),
                BasicBlock("body", [
                    Instruction("-", "%1", ("%1", 1)),
                    Instruction("jump", targets=("test",)),
                ]),
                BasicBlock("exit", [
                    Instruction("+", "r", ("%1", "%3")),
                    Instruction("return", operands=("r",)),
                ]),
            ],
        )
        self.assertEqual(report(function)["cfg"], {
            "entry": ["test"],
            "test": ["body", "exit"],
            "body": ["test"],
            "exit": [],
        })

        live_in, live_out = liveness(function)
        self.assertEqual(live_in, {
            "entry": {"n"},
            "test": {"%1", "%3"},
            "body": {"%1", "%3"},
            "exit": {"%1", "%3"},
        })
        self.assertEqual(live_out, {
            "entry": {"%1", "%3"},
            "test": {"%1", "%3"},
            "body": {"%1", "%3"},
            "exit": set(),
        })
        graph = interference(function, live_out)
        self.assertEqual(graph, {
            "%1": {"%2", "%3"},
            "%2": {"%1", "%3"},
            "%3": {"%1", "%2"},
        })
        self.assertEqual(color(graph), {"%1": 0, "%2": 1, "%3": 2})


class OptimizationTests(unittest.TestCase):
    def test_folds_constants_propagates_results_and_simplifies_identity(self):
        original = [
            Instruction("+", "%1", (2, 3)),
            Instruction("*", "%2", ("n", 1)),
            Instruction("+", "r", ("%2", "%1")),
            Instruction("return", operands=("r",)),
        ]
        function = Function(
            name="calculate",
            params=("n",),
            returns=("r",),
            types={"n": "int", "r": "int", "%1": "int", "%2": "int"},
            blocks=[BasicBlock("entry", original.copy())],
        )
        optimized = optimize(function)
        self.assertEqual(optimized.blocks, [
            BasicBlock("entry", [
                Instruction("move", "%2", ("n",)),
                Instruction("+", "r", ("%2", 5)),
                Instruction("return", operands=("r",)),
            ]),
        ])
        self.assertEqual(optimized.types, {"n": "int", "r": "int", "%2": "int"})
        self.assertEqual(function.blocks[0].instructions, original)

    def test_eliminates_dead_write_and_preserves_live_value_and_division(self):
        assign_result = Instruction("move", "r", ("n",))
        division = Instruction("/", "%1", (10, "n"))
        jump = Instruction("jump", targets=("exit",))
        exit_block = BasicBlock("exit", [Instruction("return", operands=("r",))])
        function = Function(
            name="divide",
            params=("n",),
            returns=("r",),
            types={"n": "int", "r": "int", "unused": "int", "%1": "int"},
            blocks=[
                BasicBlock("entry", [assign_result, division, Instruction("move", "unused", (41,)), jump]),
                exit_block,
            ],
        )
        self.assertEqual(optimize(function).blocks, [
            BasicBlock("entry", [assign_result, division, jump]),
            exit_block,
        ])


class IRCommandTests(unittest.TestCase):
    maxDiff = None

    def test_ir_builder_prints_the_showcase_snapshot(self):
        output = StringIO()
        with redirect_stdout(output):
            status = ir_builder([str(SHOWCASE)])
        self.assertEqual(status, 0)
        self.assertEqual(output.getvalue(), SHOWCASE.with_suffix(".ir").read_text(encoding="utf-8"))

    def test_ir_builder_no_opt_skips_optimization(self):
        output = StringIO()
        with patch("hohotunchik.ir.report.optimize") as optimizer, redirect_stdout(output):
            status = ir_builder(["--no-opt", str(SHOWCASE)])
        self.assertEqual(status, 0)
        optimizer.assert_not_called()
        snapshot = SHOWCASE.with_suffix(".ir").read_text(encoding="utf-8")
        self.assertEqual(output.getvalue(), snapshot.split("\n# After optimization", 1)[0].rstrip() + "\n")

    def test_showcase_returns_same_result_before_and_after_optimization(self):
        ast, diagnostics = build_frontend().check(SHOWCASE.read_text(encoding="utf-8"))
        self.assertEqual(diagnostics, [])
        assert ast is not None
        original = lower(ast)
        optimized = [optimize(function) for function in original]
        for stage, functions in (("before", original), ("after", optimized)):
            for arguments, expected in (((2, 3), 32), ((-6, 20), 0)):
                with self.subTest(stage=stage, arguments=arguments):
                    self.assertEqual(execute(functions, "main", arguments), expected)

    def test_funny_source_produces_optimized_and_colored_ir(self):
        source = dedent("""\
            main(a:int, b:int) returns r:int {
                folded = 2 * 3;
                dead = 41;
                r = (a + folded) * (b + 1);
                if (a > 0) r = r + 1;
            }
        """)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "program.funny"
            path.write_text(source, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "hohotunchik", "ir", str(path)],
                capture_output=True,
                encoding="utf-8",
                timeout=10,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        output = json.loads(result.stdout)
        before, after = output["before"]["main"], output["after"]["main"]

        self.assertEqual(before["ir"], dedent("""\
            main(a:int, b:int) returns int
            entry:
                %1 = * 2 3
                folded = move %1
                dead = move 41
                %3 = + a folded
                %4 = + b 1
                %2 = * %3 %4
                r = move %2
                %5 = > a 0
                branch %5 then_1 end_if_2
            then_1:
                %6 = + r 1
                r = move %6
                jump end_if_2
            end_if_2:
                return r
        """).splitlines())
        self.assertEqual(after["ir"], dedent("""\
            main(a:int, b:int) returns int
            entry:
                %3 = + a 6
                %4 = + b 1
                %2 = * %3 %4
                r = move %2
                %5 = > a 0
                branch %5 then_1 end_if_2
            then_1:
                %6 = + r 1
                r = move %6
                jump end_if_2
            end_if_2:
                return r
        """).splitlines())
        self.assertEqual(before["metrics"], {"instructions": 13, "temporaries": 6, "colors": 2})
        self.assertEqual(after["metrics"], {"instructions": 10, "temporaries": 5, "colors": 2})
        self.assertEqual(after["cfg"], {
            "entry": ["then_1", "end_if_2"],
            "then_1": ["end_if_2"],
            "end_if_2": [],
        })
        self.assertEqual(after["interference"], {
            "%2": [],
            "%3": ["%4"],
            "%4": ["%3"],
            "%5": [],
            "%6": [],
        })
        self.assertEqual(after["colors"], {"%2": 0, "%3": 0, "%4": 1, "%5": 0, "%6": 0})
