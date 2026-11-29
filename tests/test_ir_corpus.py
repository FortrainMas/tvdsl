from pathlib import Path
import unittest

from hohotunchik.ast import build_frontend
from hohotunchik.ir.lower import lower
from hohotunchik.ir.report import ir_report, render_report


FIXTURES = Path(__file__).with_name("fixtures") / "hw4"


class IRCorpusTests(unittest.TestCase):
    maxDiff = None

    def test_funny_programs_against_ir_and_analysis_snapshots(self):
        frontend = build_frontend()
        programs = sorted(FIXTURES.glob("*.funny"))
        self.assertTrue(programs)
        for path in programs:
            with self.subTest(program=path.name):
                ast, diagnostics = frontend.check(path.read_text(encoding="utf-8"))
                self.assertEqual(diagnostics, [])
                self.assertIsNotNone(ast)
                expected = path.with_suffix(".ir").read_text(encoding="utf-8")
                self.assertEqual(render_report(ir_report(lower(ast))), expected)
