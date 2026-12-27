import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from hohotunchik.ast import build_frontend
from hohotunchik.ir.lower import lower
from hohotunchik.ir.optimize import optimize
from hohotunchik.jvm import java_tool


PROJECT = Path(__file__).with_name("fixtures") / "project"
GROWARRAY = PROJECT / "growarray.funny"
JAVA_INTEROP_EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "java_interop"


def cli(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "hohotunchik", *args], capture_output=True, text=True,
    )


class ProjectCompilerTests(unittest.TestCase):
    def test_array_update_tokens_and_typed_ast(self) -> None:
        source = GROWARRAY.read_text(encoding="utf-8")
        frontend = build_frontend()
        tokens, diagnostics = frontend.lexer.tokenize(source)
        self.assertEqual(diagnostics, [])
        self.assertEqual(
            [(token.kind, token.text, token.col) for token in tokens if token.line == 2],
            [
                ("IDENT", "r", 5), ("LBRACKET", "[", 6), ("INT", "0", 7),
                ("RBRACKET", "]", 8), ("ASSIGN", "=", 10), ("INT", "42", 12),
                ("SEMI", ";", 14),
            ],
        )

        ast, diagnostics = frontend.check(source)
        self.assertEqual(diagnostics, [])
        assert ast is not None
        functions = {item["name"]: item for item in ast["items"]}
        assignment = functions["grow"]["body"]["body"][0]
        update = assignment["value"]
        self.assertEqual(assignment["targets"], ["r"])
        self.assertEqual((update["node"], update["name"], update["sugar"]), ("call", "set", True))
        self.assertEqual(update["type"], "int[]")
        array, index, value = update["args"]
        self.assertEqual((array["name"], array["type"]), ("r", "int[]"))
        self.assertEqual((index["value"], value["value"]), (0, 42))

        locals_function = functions["locals"]
        self.assertIsNone(locals_function["uses"][0]["type"])
        self.assertEqual(
            locals_function["locals"],
            [{"name": "inferred", "type": "int[]"}, {"name": "typed", "type": "int[]"}],
        )

    def test_dead_store_does_not_remove_inferred_array_from_entry_locals(self) -> None:
        ast, diagnostics = build_frontend().check(GROWARRAY.read_text(encoding="utf-8"))
        self.assertEqual(diagnostics, [])
        assert ast is not None
        empty_length = next(function for function in lower(ast) if function.name == "emptyLength")
        optimized = optimize(empty_length)
        self.assertEqual(optimized.types["unused"], "int[]")
        instructions = [instruction for block in optimized.blocks for instruction in block.instructions]
        self.assertFalse(any(instruction.result == "unused" for instruction in instructions))

    def test_compile_rejects_bad_sources_without_creating_class_files(self) -> None:
        programs = sorted((PROJECT / "invalid").glob("*.funny"))
        self.assertTrue(programs)
        with TemporaryDirectory() as directory:
            output = Path(directory)
            for source in programs:
                with self.subTest(program=source.name):
                    expected = source.with_suffix(".txt").read_text(encoding="utf-8").splitlines()
                    self.assertTrue(expected)
                    result = cli("compile", source, "-o", output)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stderr.splitlines(), [f"{source}:{line}" for line in expected])
                    self.assertEqual(list(output.glob("*.class")), [])


class ProjectJvmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        for tool in ("java", "javac"):
            try:
                result = subprocess.run([java_tool(tool), "-version"], capture_output=True)
            except FileNotFoundError as error:
                raise unittest.SkipTest("JDK required for JVM tests") from error
            if result.returncode:
                raise unittest.SkipTest("JDK required for JVM tests")
        cls.cases_by_program = json.loads((PROJECT / "jvm_cases.json").read_text(encoding="utf-8"))

    def test_generated_class_matches_fixtures(self) -> None:
        sources = sorted(PROJECT.glob("*.funny"))
        self.assertTrue(sources)
        self.assertEqual(
            {source.stem for source in sources},
            {path.stem for path in PROJECT.glob("*.class")},
        )
        with TemporaryDirectory() as directory:
            output = Path(directory)
            for source in sources:
                with self.subTest(program=source.name):
                    expected_class = source.with_suffix(".class")
                    result = cli("compile", source, "-o", output)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    class_bytes = (output / expected_class.name).read_bytes()
                    self.assertEqual(class_bytes[:8], bytes.fromhex("ca fe ba be 00 00 00 31"))
                    self.assertEqual(class_bytes, expected_class.read_bytes())

    def test_java_source_demo_on_jvm(self) -> None:
        with TemporaryDirectory() as directory:
            output = Path(directory)
            result = cli("compile", JAVA_INTEROP_EXAMPLE / "FunnyArrays.funny", "-o", output)
            self.assertEqual(result.returncode, 0, result.stderr)

            demo = subprocess.run(
                [java_tool("java"), "-cp", output, JAVA_INTEROP_EXAMPLE / "Main.java"],
                capture_output=True, text=True,
            )
            self.assertEqual(demo.returncode, 0, demo.stderr)
            self.assertEqual(demo.stdout.splitlines(), [
                "Original: [3, 2]",
                "Updated: [3, 2, 0, 0, 9]",
                "Updated length: 5",
            ])

    def test_java_client_of_generated_module(self) -> None:
        for flags in ([], ["--no-opt"]):
            with self.subTest(flags=flags), TemporaryDirectory() as directory:
                output = Path(directory)
                result = cli("compile", *flags, GROWARRAY, "--class-name", "GrowthModule", "-o", output)
                self.assertEqual(result.returncode, 0, result.stderr)
                class_file = output / "GrowthModule.class"
                self.assertEqual(result.stdout.strip(), str(class_file))
                self.assertEqual(class_file.read_bytes()[:4], bytes.fromhex("cafebabe"))
                self.assertEqual(
                    {path.name for path in output.glob("*.class")},
                    {"GrowthModule.class", "ImmutableIntArray.class"},
                )

                compile_probe = subprocess.run(
                    [java_tool("javac"), "-cp", output, "-d", output, PROJECT / "ProjectProbe.java"],
                    capture_output=True, text=True,
                )
                self.assertEqual(compile_probe.returncode, 0, compile_probe.stderr)
                probe = subprocess.run(
                    [java_tool("java"), "-Xverify:all", "-cp", output, "ProjectProbe"],
                    capture_output=True, text=True,
                )
                self.assertEqual(probe.returncode, 0, probe.stderr)
                self.assertEqual(probe.stdout.strip(), "JVM ABI and array growth OK")

    def test_run_fixture_programs_before_and_after_optimization(self) -> None:
        for filename in self.cases_by_program:
            if filename not in {"reverse.funny", "sqrt.funny"}:
                self.check_program_on_jvm(filename)

    def test_reverse_arrays_on_jvm(self) -> None:
        self.check_program_on_jvm("reverse.funny")

    def test_integer_square_root_on_jvm(self) -> None:
        self.check_program_on_jvm("sqrt.funny")

    def check_program_on_jvm(self, filename: str) -> None:
        cases = self.cases_by_program[filename]
        self.assertTrue(cases, filename)
        for flags in ([], ["--no-opt"]):
            for case in cases:
                function, args = case["function"], case["args"]
                with self.subTest(flags=flags, program=filename, function=function, args=args):
                    result = cli("run", *flags, PROJECT / filename, function, *args)
                    if "exception" in case:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(f'Exception in thread "main" {case["exception"]}', result.stderr)
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(result.stdout.strip(), case["stdout"])
