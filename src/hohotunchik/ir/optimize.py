from dataclasses import replace
from operator import add, eq, ge, gt, le, lt, mul, ne, sub

from .analysis import liveness
from .model import BasicBlock, Function, Instruction, int32


BINARY = {"+": add, "-": sub, "*": mul, "==": eq, "!=": ne, "<": lt, "<=": le, ">": gt, ">=": ge}
PURE = set(BINARY) | {"move", "neg", "not"}


def optimize(function: Function) -> Function:
    blocks = [propagate(block) for block in function.blocks]
    blocks = reachable_blocks(blocks)
    while True:
        _, live_out = liveness(replace(function, blocks=blocks))
        reduced = [eliminate_dead(block, live_out[block.label]) for block in blocks]
        if reduced == blocks:
            break
        blocks = reduced

    used = set(function.params) | set(function.returns)
    for block in blocks:
        for instruction in block.instructions:
            used.update(instruction.uses())
            if instruction.result is not None:
                used.add(instruction.result)
    # Named array variables still require initialization after dead stores are removed.
    types = {
        name: type_name
        for name, type_name in function.types.items()
        if name in used or (type_name == "int[]" and not name.startswith("%"))
    }
    return replace(function, blocks=blocks, types=types)


def propagate(block: BasicBlock) -> BasicBlock:
    constants: dict[str, int] = {}
    instructions = []
    for instruction in block.instructions:
        operands = tuple(
            constants.get(value, value) if isinstance(value, str) else value
            for value in instruction.operands
        )
        reduced = simplify(replace(instruction, operands=operands))
        result = reduced.result
        if result is not None:
            if reduced.op == "move" and isinstance(reduced.operands[0], int):
                constants[result] = reduced.operands[0]
            else:
                constants.pop(result, None)
        instructions.append(reduced)
    return BasicBlock(block.label, instructions)


def simplify(instruction: Instruction) -> Instruction:
    op, operands = instruction.op, instruction.operands
    result = instruction.result
    if op == "branch" and isinstance(operands[0], int):
        index = 0 if operands[0] else 1
        return Instruction("jump", targets=(instruction.targets[index],))
    if op in ("neg", "not") and isinstance(operands[0], int):
        folded = int32(-operands[0]) if op == "neg" else int(not operands[0])
        return Instruction("move", result, (folded,))
    if op not in BINARY and op != "/":
        return instruction

    left, right = operands
    if isinstance(left, int) and isinstance(right, int):
        if op == "/":
            if right == 0:
                return instruction
            quotient = abs(left) // abs(right)
            folded = -quotient if (left < 0) != (right < 0) else quotient
        else:
            folded = BINARY[op](left, right)
        return Instruction("move", result, (int32(int(folded)),))

    if (op in ("+", "-") and right == 0) or (op in ("*", "/") and right == 1):
        return Instruction("move", result, (left,))
    if (op == "+" and left == 0) or (op == "*" and left == 1):
        return Instruction("move", result, (right,))
    if op == "*" and (left == 0 or right == 0):
        return Instruction("move", result, (0,))
    return instruction


def reachable_blocks(blocks: list[BasicBlock]) -> list[BasicBlock]:
    by_label = {block.label: block for block in blocks}
    visited = set()
    pending = [blocks[0].label]
    while pending:
        label = pending.pop()
        if label not in visited:
            visited.add(label)
            pending.extend(by_label[label].successors)
    return [block for block in blocks if block.label in visited]


def eliminate_dead(block: BasicBlock, live_out: set[str]) -> BasicBlock:
    live = set(live_out)
    instructions = []
    for instruction in reversed(block.instructions):
        result = instruction.result
        if instruction.op == "move" and instruction.operands == (result,):
            continue
        if result is not None and result not in live and instruction.op in PURE:
            continue
        if result is not None:
            live.discard(result)
        live.update(instruction.uses())
        instructions.append(instruction)
    return BasicBlock(block.label, list(reversed(instructions)))
