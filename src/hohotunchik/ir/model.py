from dataclasses import dataclass

Operand = str | int


@dataclass(frozen=True)
class Instruction:
    op: str
    result: str | None = None
    operands: tuple[Operand, ...] = ()
    targets: tuple[str, ...] = ()
    callee: str | None = None

    def uses(self) -> set[str]:
        return {operand for operand in self.operands if isinstance(operand, str)}

    def __str__(self) -> str:
        args = [str(value) for value in self.operands]
        args.extend(self.targets)
        if self.callee is not None:
            args.insert(0, self.callee)
        instruction = " ".join([self.op, *args])
        return f"{self.result} = {instruction}" if self.result is not None else instruction


@dataclass
class BasicBlock:
    label: str
    instructions: list[Instruction]

    @property
    def successors(self) -> tuple[str, ...]:
        return self.instructions[-1].targets


@dataclass
class Function:
    name: str
    params: tuple[str, ...]
    returns: tuple[str, ...]
    types: dict[str, str]
    blocks: list[BasicBlock]

    @property
    def return_types(self) -> tuple[str, ...]:
        return tuple(self.types[name] for name in self.returns)

    @property
    def result_type(self) -> str:
        return return_type(self.return_types)

    def __str__(self) -> str:
        params = ", ".join(f"{param}:{self.types[param]}" for param in self.params)
        lines = [f"{self.name}({params}) returns {', '.join(self.return_types)}"]
        for block in self.blocks:
            lines.append(f"{block.label}:")
            lines.extend(f"    {instruction}" for instruction in block.instructions)
        return "\n".join(lines)


def return_type(types: tuple[str, ...]) -> str:
    if len(types) == 1:
        return types[0]
    return "tuple" if all(value == "int" for value in types) else "mixed_tuple"


def int32(value: int) -> int:
    return (value + 2**31) % 2**32 - 2**31
