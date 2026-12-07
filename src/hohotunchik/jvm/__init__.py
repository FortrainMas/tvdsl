from collections.abc import Sequence
import os
from pathlib import Path
import subprocess

from ..ir.model import Function
from .emit import ARRAY, emit_class


RUNTIME = Path(__file__).with_name(f"{ARRAY}.java")
RUNNER = Path(__file__).with_name("Runner.java")


def java_tool(name: str) -> str:
    java_home = os.environ.get("JAVA_HOME")
    return str(Path(java_home) / "bin" / name) if java_home else name


def install_runtime(output_dir: Path) -> None:
    class_file = output_dir / f"{ARRAY}.class"
    if not class_file.is_file() or class_file.stat().st_mtime_ns < RUNTIME.stat().st_mtime_ns:
        subprocess.run(
            [java_tool("javac"), "--release", "8", "-Xlint:-options", "-d", str(output_dir), str(RUNTIME)],
            check=True,
        )


def compile_module(functions: Sequence[Function], class_name: str, output_dir: str | Path) -> Path:
    data = emit_class(functions, class_name)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if any("int[]" in function.types.values() for function in functions):
        install_runtime(output_dir)
    output = output_dir / f"{class_name}.class"
    output.write_bytes(data)
    return output


def run_module(output: Path, method: str, arguments: list[str]) -> int:
    result = subprocess.run(
        [java_tool("java"), "--class-path", str(output.parent.resolve()), str(RUNNER),
         output.stem, method, *arguments],
        check=False,
    )
    return result.returncode
