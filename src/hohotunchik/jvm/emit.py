from collections.abc import Sequence
import re

from ..ir.analysis import liveness
from ..ir.model import Function, Instruction, Operand
from .classfile import Bytecode, ClassFile, ConstantPool


ARRAY = "ImmutableIntArray"
INTEGER = "java/lang/Integer"
T_INT = b"\x0a"
DESCRIPTOR = {
    "int": "I",
    "bool": "I",
    "int[]": f"L{ARRAY};",
    "tuple": "[I",
    "mixed_tuple": "[Ljava/lang/Object;",
}
NUMERIC = {"int", "bool"}
ARITHMETIC = {"+": "iadd", "-": "isub", "*": "imul", "/": "idiv", "neg": "ineg"}
COMPARE = {
    "==": "if_icmpeq", "!=": "if_icmpne", "<": "if_icmplt",
    ">=": "if_icmpge", ">": "if_icmpgt", "<=": "if_icmple",
}


def method_descriptor(function: Function) -> str:
    params = "".join(DESCRIPTOR[function.types[name]] for name in function.params)
    return f"({params}){DESCRIPTOR[function.result_type]}"


class MethodEmitter:
    def __init__(
        self,
        function: Function,
        owner: str,
        signatures: dict[str, str],
        pool: ConstantPool,
    ) -> None:
        self.function = function
        self.owner = owner
        self.signatures = signatures
        self.code = Bytecode(pool)
        self.slots = {name: index for index, name in enumerate(function.types)}

    def load(self, operand: Operand) -> None:
        if isinstance(operand, int):
            self.code.constant(operand)
        else:
            operation = "iload" if self.function.types[operand] in NUMERIC else "aload"
            self.code.local(operation, self.slots[operand])

    def store(self, destination: str) -> None:
        operation = "istore" if self.function.types[destination] in NUMERIC else "astore"
        self.code.local(operation, self.slots[destination])

    def emit(self) -> tuple[bytes, int, int]:
        """Return the bytecode, maximum stack depth, and number of local slots."""
        if len(self.function.params) > 255 or len(self.slots) > 65535:
            raise ValueError(f"{self.function.name}: JVM parameter or local variable limit exceeded")
        live_in, _ = liveness(self.function)
        live_on_entry = live_in[self.function.blocks[0].label]
        for name, type_name in self.function.types.items():
            if name in self.function.params or name.startswith("%"):
                continue
            if type_name in NUMERIC:
                if name not in live_on_entry:
                    continue
                self.code.constant(0)
            elif type_name == "int[]":
                self.code.constant(0)
                self.code.emit("newarray", T_INT)
                self.code.invoke("invokestatic", ARRAY, "of", f"([I)L{ARRAY};")
            else:
                self.code.emit("aconst_null")
            self.store(name)

        max_stack = 4  # Tuple packing uses the array reference twice, the index, and the value.
        for block in self.function.blocks:
            self.code.mark(block.label)
            for instruction in block.instructions:
                max_stack = max(max_stack, len(instruction.operands))
                self.instruction(instruction)
        return self.code.finish(), max_stack, len(self.slots)

    def instruction(self, instruction: Instruction) -> None:
        op = instruction.op
        if op == "return":
            self.return_values(instruction.operands)
            return
        if op == "jump":
            self.code.jump("goto_w", instruction.targets[0])
            return

        for operand in instruction.operands:
            self.load(operand)
        if op == "branch":
            yes, no = instruction.targets
            jump_to_no = object()
            self.code.jump("ifeq", jump_to_no)
            self.code.jump("goto_w", yes)
            self.code.mark(jump_to_no)
            self.code.jump("goto_w", no)
            return
        result = instruction.result
        if result is None:
            raise ValueError(f"IR instruction {op!r} requires a result")
        if op in ARITHMETIC:
            self.code.emit(ARITHMETIC[op])
        elif op in COMPARE:
            self.compare(COMPARE[op])
        elif op == "not":
            self.code.constant(1)
            self.code.emit("ixor")
        elif op == "call":
            callee = instruction.callee
            if callee is None:
                raise ValueError("IR call instruction requires a callee")
            self.code.invoke("invokestatic", self.owner, callee, self.signatures[callee])
        elif op == "get":
            self.code.invoke("invokevirtual", ARRAY, "get", "(I)I")
        elif op == "length":
            self.code.invoke("invokevirtual", ARRAY, "length", "()I")
        elif op == "with":
            self.code.invoke("invokevirtual", ARRAY, "with", f"(II)L{ARRAY};")
        elif op == "tuple_get":
            source = instruction.operands[0]
            if not isinstance(source, str):
                raise ValueError("IR tuple_get instruction requires a tuple variable")
            self.tuple_get(source, result)
        elif op != "move":
            raise ValueError(f"unsupported IR instruction {op}")
        self.store(result)

    def compare(self, operation: str) -> None:
        yes = object()
        done = object()
        self.code.jump(operation, yes)
        self.code.constant(0)
        self.code.jump("goto_w", done)
        self.code.mark(yes)
        self.code.constant(1)
        self.code.mark(done)

    def tuple_get(self, source: str, destination: str) -> None:
        if self.function.types[source] == "tuple":
            self.code.emit("iaload")
        else:
            self.code.emit("aaload")
            if self.function.types[destination] == "int":
                self.code.class_operand("checkcast", INTEGER)
                self.code.invoke("invokevirtual", INTEGER, "intValue", "()I")
            else:
                self.code.class_operand("checkcast", ARRAY)

    def return_values(self, operands: tuple[Operand, ...]) -> None:
        type_name = self.function.result_type
        if len(operands) == 1:
            self.load(operands[0])
            self.code.emit("ireturn" if type_name in NUMERIC else "areturn")
            return

        self.code.constant(len(operands))
        mixed = type_name == "mixed_tuple"
        if mixed:
            self.code.class_operand("anewarray", "java/lang/Object")
        else:
            self.code.emit("newarray", T_INT)

        for index, (operand, value_type) in enumerate(zip(operands, self.function.return_types)):
            self.code.emit("dup")
            self.code.constant(index)
            self.load(operand)
            if mixed and value_type == "int":
                self.code.invoke("invokestatic", INTEGER, "valueOf", f"(I)L{INTEGER};")
            self.code.emit("aastore" if mixed else "iastore")
        self.code.emit("areturn")


def valid_class_name(name: str) -> bool:
    return name != ARRAY and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name) is not None


def emit_class(functions: Sequence[Function], class_name: str) -> bytes:
    if not valid_class_name(class_name):
        raise ValueError(f"invalid JVM class name: {class_name!r}")
    class_file = ClassFile(class_name)
    signatures = {function.name: method_descriptor(function) for function in functions}
    for function in functions:
        emitter = MethodEmitter(function, class_name, signatures, class_file.pool)
        code, max_stack, max_locals = emitter.emit()
        class_file.add_method(function.name, signatures[function.name], code, max_stack, max_locals)
    return class_file.to_bytes()
