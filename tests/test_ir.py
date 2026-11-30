from dataclasses import replace
from pathlib import Path
import unittest

from ir_execution import execute

from hohotunchik.ast import build_frontend
from hohotunchik.ir.analysis import report
from hohotunchik.ir.lower import lower
from hohotunchik.ir.model import Function
from hohotunchik.ir.optimize import optimize
from hohotunchik.ir.report import ir_report, render_report


FIXTURES = Path(__file__).with_name("fixtures") / "hw4"


class IRTests(unittest.TestCase):
    maxDiff = None

    def check_case(
        self,
        name: str,
        examples: tuple[tuple[tuple[int, ...], int], ...],
        *,
        entry_point: str = "main",
    ) -> tuple[list[Function], list[Function]]:
        source = (FIXTURES / f"{name}.funny").read_text(encoding="utf-8")
        ast, diagnostics = build_frontend().check(source)
        self.assertEqual(diagnostics, [])
        assert ast is not None

        original = lower(ast)
        optimized = [optimize(function) for function in original]
        snapshot = (FIXTURES / f"{name}.ir").read_text(encoding="utf-8")
        self.assertEqual(render_report(ir_report(original)), snapshot)

        for arguments, expected in examples:
            with self.subTest(arguments=arguments):
                self.assertEqual(execute(original, entry_point, arguments), expected)
                self.assertEqual(execute(optimized, entry_point, arguments), expected)
        return original, optimized

    def test_folding_propagation_dead_code_and_unreachable_blocks(self) -> None:
        original, optimized = self.check_case("optimization_showcase", (((2, 3), 32), ((-6, 20), 0)))
        before, = original
        after, = optimized
        self.assertEqual(len(before.blocks), 4)
        self.assertEqual(len(after.blocks), 3)
        self.assertEqual(report(before)["metrics"], {"instructions": 16, "temporaries": 8, "colors": 2})
        self.assertEqual(report(after)["metrics"], {"instructions": 7, "temporaries": 3, "colors": 2})

    def test_algebraic_identities(self) -> None:
        self.check_case("algebraic_identities", (((-7,), -7), ((0,), 0)))

    def test_nested_loops_and_liveness(self) -> None:
        self.check_case("nested_while", (((0,), 0), ((3,), 10)))

    def test_branching_recursive_call_and_return(self) -> None:
        self.check_case("recursive_call", (((1,), 1), ((5,), 120)), entry_point="fact")

    def test_dce_preserves_division_that_may_throw(self) -> None:
        original, optimized = self.check_case("division_may_throw", (((3,), 5),))
        with self.assertRaises(ZeroDivisionError):
            execute(original, "main", (0,))
        with self.assertRaises(ZeroDivisionError):
            execute(optimized, "main", (0,))

    def test_coloring_reuses_two_slots_after_dce(self) -> None:
        examples = (((2, 3, 4), 52), ((0, -6, 3), -1))
        original, optimized = self.check_case("color_reuse", examples)
        original_function, = original
        optimized_function, = optimized
        before, after = report(original_function), report(optimized_function)

        self.assertEqual(before["metrics"], {"instructions": 12, "temporaries": 9, "colors": 3})
        self.assertEqual(after["metrics"], {"instructions": 6, "temporaries": 4, "colors": 2})
        self.assertEqual(len({before["colors"][name] for name in ("%2", "%4", "%5")}), 3)
        self.assertEqual(after["colors"], {"%6": 0, "%7": 0, "%8": 0, "%9": 1})

        # Rewrite temporaries to use one storage location per color.
        slots = {name: f"slot{number}" for name, number in after["colors"].items()}
        block, = optimized_function.blocks
        instructions = []
        for instruction in block.instructions:
            result = instruction.result
            if result is not None:
                result = slots.get(result, result)
            operands = tuple(
                slots.get(operand, operand) if isinstance(operand, str) else operand
                for operand in instruction.operands
            )
            instructions.append(replace(instruction, result=result, operands=operands))
        assigned = replace(
            optimized_function,
            blocks=[replace(block, instructions=instructions)],
            types={slots.get(name, name): kind for name, kind in optimized_function.types.items()},
        )
        self.assertEqual([str(instruction) for instruction in instructions], [
            "slot0 = + a 4",
            "slot1 = + b 5",
            "slot0 = * slot0 slot1",
            "slot0 = + slot0 c",
            "r = move slot0",
            "return r",
        ])

        for arguments, expected in examples:
            with self.subTest(arguments=arguments):
                self.assertEqual(execute([assigned], "main", arguments), expected)
