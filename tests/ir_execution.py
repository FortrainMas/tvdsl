from operator import add, eq, ge, gt, le, lt, mul, ne, sub

from hohotunchik.ir.model import Function, int32


type Value = int | tuple[Value, ...]

BINARY = {"+": add, "-": sub, "*": mul, "==": eq, "!=": ne, "<": lt, "<=": le, ">": gt, ">=": ge}


def execute(functions: list[Function], name: str, arguments: tuple[Value, ...]) -> Value:
    """Execute IR for before/after comparisons in the test suite."""
    definitions = {function.name: function for function in functions}
    remaining_steps = 10_000

    def call(function: Function, arguments: tuple[Value, ...]) -> Value:
        nonlocal remaining_steps
        values = dict(zip(function.params, arguments, strict=True))
        blocks = {block.label: block for block in function.blocks}
        label = function.blocks[0].label
        while True:
            for instruction in blocks[label].instructions:
                remaining_steps -= 1
                if remaining_steps < 0:
                    raise AssertionError("IR execution exceeded the test step limit")
                operands = tuple(
                    values[operand] if isinstance(operand, str) else operand
                    for operand in instruction.operands
                )
                op = instruction.op
                if op == "return":
                    return operands[0] if len(operands) == 1 else operands
                if op == "jump":
                    label = instruction.targets[0]
                    break
                if op == "branch":
                    label = instruction.targets[0 if operands[0] else 1]
                    break

                assert instruction.result is not None
                if op == "call":
                    assert instruction.callee is not None
                    result = call(definitions[instruction.callee], operands)
                else:
                    result = evaluate(op, operands)
                values[instruction.result] = result
            else:
                raise AssertionError(f"IR block {label!r} has no terminator")

    return call(definitions[name], arguments)


def evaluate(op: str, operands: tuple[Value, ...]) -> Value:
    if op == "move":
        return operands[0]
    if op == "not":
        return int(not operands[0])
    if op == "neg":
        value = operands[0]
        assert isinstance(value, int)
        return int32(-value)
    if op == "length":
        array = operands[0]
        assert isinstance(array, tuple)
        return len(array)
    if op in ("get", "tuple_get", "with"):
        array, index, *rest = operands
        assert isinstance(array, tuple) and isinstance(index, int)
        if not 0 <= index < len(array):
            raise IndexError(index)
        if op == "with":
            return array[:index] + (rest[0],) + array[index + 1:]
        return array[index]
    if op == "/" or op in BINARY:
        left, right = operands
        assert isinstance(left, int) and isinstance(right, int)
        if op == "/":
            quotient = abs(left) // abs(right)
            return int32(-quotient if (left < 0) != (right < 0) else quotient)
        return int32(int(BINARY[op](left, right)))
    raise AssertionError(f"Unsupported IR instruction {op!r}")
