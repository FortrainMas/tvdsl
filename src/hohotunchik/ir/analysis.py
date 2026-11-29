from itertools import combinations
from typing import TypedDict

from .model import Function


type LiveSets = dict[str, set[str]]
type InterferenceGraph = dict[str, set[str]]


class AnalysisMetrics(TypedDict):
    instructions: int
    temporaries: int
    colors: int


class AnalysisReport(TypedDict):
    cfg: dict[str, list[str]]
    liveness: dict[str, dict[str, list[str]]]
    interference: dict[str, list[str]]
    colors: dict[str, int]
    metrics: AnalysisMetrics


def liveness(function: Function) -> tuple[LiveSets, LiveSets]:
    live_in: LiveSets = {block.label: set() for block in function.blocks}
    live_out: LiveSets = {block.label: set() for block in function.blocks}
    changed = True
    while changed:
        changed = False
        for block in reversed(function.blocks):
            out: set[str] = set()
            for successor in block.successors:
                out.update(live_in[successor])

            live = set(out)
            for instruction in reversed(block.instructions):
                if instruction.result is not None:
                    live.discard(instruction.result)
                live.update(instruction.uses())

            if live != live_in[block.label] or out != live_out[block.label]:
                live_in[block.label] = live
                live_out[block.label] = out
                changed = True
    return live_in, live_out


def interference(function: Function, live_out: LiveSets) -> InterferenceGraph:
    graph: InterferenceGraph = {}
    for block in function.blocks:
        live = set(live_out[block.label])
        for instruction in reversed(block.instructions):
            destination = instruction.result
            simultaneous = set(live)
            if destination is not None:
                simultaneous.add(destination)
                live.discard(destination)
            add_conflicts(graph, simultaneous)

            live.update(instruction.uses())
            add_conflicts(graph, live)
    return graph


def add_conflicts(graph: InterferenceGraph, variables: set[str]) -> None:
    temporaries = [name for name in variables if name.startswith("%")]
    for name in temporaries:
        graph.setdefault(name, set())
    for first, second in combinations(temporaries, 2):
        graph[first].add(second)
        graph[second].add(first)


def color(graph: InterferenceGraph) -> dict[str, int]:
    colors: dict[str, int] = {}
    order = sorted(graph, key=lambda name: (-len(graph[name]), int(name[1:])))
    for name in order:
        taken = {colors[other] for other in graph[name] if other in colors}
        candidate = 0
        while candidate in taken:
            candidate += 1
        colors[name] = candidate
    return colors


def report(function: Function) -> AnalysisReport:
    live_in, live_out = liveness(function)
    graph = interference(function, live_out)
    colors = color(graph)
    return {
        "cfg": {block.label: list(block.successors) for block in function.blocks},
        "liveness": {
            label: {"in": sorted(live_in[label]), "out": sorted(live_out[label])}
            for label in live_in
        },
        "interference": {name: sorted(graph[name]) for name in sorted(graph)},
        "colors": colors,
        "metrics": {
            "instructions": sum(len(block.instructions) for block in function.blocks),
            "temporaries": len(graph),
            "colors": len(set(colors.values())),
        },
    }
