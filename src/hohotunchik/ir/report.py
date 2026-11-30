from .analysis import AnalysisReport, report
from .model import Function
from .optimize import optimize


class FunctionReport(AnalysisReport):
    ir: list[str]


type IRReport = dict[str, dict[str, FunctionReport]]


def ir_report(functions: list[Function], *, include_optimized: bool = True) -> IRReport:
    def stage(items: list[Function]) -> dict[str, FunctionReport]:
        return {function.name: {"ir": str(function).splitlines(), **report(function)} for function in items}

    stages = {"before": stage(functions)}
    if include_optimized:
        stages["after"] = stage([optimize(function) for function in functions])
    return stages


def render_report(report: IRReport) -> str:
    sections = []
    for stage, functions in report.items():
        lines = [f"# {stage.capitalize()} optimization", ""]
        for function in functions.values():
            lines.extend(function["ir"])
            lines.append("")
            for label, successors in function["cfg"].items():
                edges = ", ".join(successors) or "-"
                lines.append(f"# CFG: {label} -> {edges}")
                live = function["liveness"][label]
                live_in = ", ".join(live["in"]) or "-"
                live_out = ", ".join(live["out"]) or "-"
                lines.append(f"# Live: {label} in [{live_in}], out [{live_out}]")
            conflicts = [
                f"{name}--{other}"
                for name, neighbors in function["interference"].items()
                for other in neighbors
                if name < other
            ]
            colors = [f"{name}={number}" for name, number in sorted(function["colors"].items())]
            lines.append(f"# Conflicts: {', '.join(conflicts) or '-'}")
            lines.append(f"# Colors: {', '.join(colors) or '-'}")
            lines.append("")
        sections.append("\n".join(lines).rstrip())
    return "\n\n".join(sections) + "\n"
