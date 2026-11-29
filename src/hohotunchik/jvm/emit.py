import re

from .classfile import Bytecode, ClassFile


ARRAY = "ImmutableIntArray"
INTEGER = "java/lang/Integer"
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


def method_descriptor(function):
    params = "".join(DESCRIPTOR[function.types[name]] for name in function.params)
    return f"({params}){DESCRIPTOR[function.result_type]}"


class MethodEmitter:
    def __init__(self, function, owner, signatures, pool):
        self.function = function
        self.owner = owner
        self.signatures = signatures
        self.code = Bytecode(pool)
        self.slots = {name: index for index, name in enumerate(function.types)}

    def load(self, operand):
        if isinstance(operand, int):
            self.code.constant(operand)
        else:
            operation = "iload" if self.function.types[operand] in NUMERIC else "aload"
            self.code.local(operation, self.slots[operand])

    def store(self, destination):
        operation = "istore" if self.function.types[destination] in NUMERIC else "astore"
        self.code.local(operation, self.slots[destination])

    def emit(self):
        if len(self.function.params) > 255 or len(self.slots) > 65535:
            raise ValueError(f"{self.function.name}: превышен предел параметров или локальных переменных JVM")
        for name, type_name in self.function.types.items():
            if name in self.function.params or name.startswith("%"):
                continue
            if type_name in NUMERIC:
                self.code.constant(0)
            else:
                self.code.emit("aconst_null")
            self.store(name)

        max_stack = 4  # При упаковке кортежа: массив, копия массива, индекс, значение.
        for block in self.function.blocks:
            self.code.mark(block.label)
            for instruction in block.instructions:
                max_stack = max(max_stack, len(instruction.operands))
                self.instruction(instruction)
        return self.code.finish(), max_stack, len(self.slots)

    def instruction(self, instruction):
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
        if op in ARITHMETIC:
            self.code.emit(ARITHMETIC[op])
        elif op in COMPARE:
            self.compare(COMPARE[op])
        elif op == "not":
            self.code.constant(1)
            self.code.emit("ixor")
        elif op == "call":
            callee = instruction.callee
            self.code.invoke("invokestatic", self.owner, callee, self.signatures[callee])
        elif op == "get":
            self.code.invoke("invokevirtual", ARRAY, "get", "(I)I")
        elif op == "length":
            self.code.invoke("invokevirtual", ARRAY, "length", "()I")
        elif op == "with":
            self.code.invoke("invokevirtual", ARRAY, "with", f"(II)L{ARRAY};")
        elif op == "tuple_get":
            self.tuple_get(instruction.operands[0], instruction.result)
        elif op != "move":
            raise ValueError(f"неподдерживаемая инструкция IR {op}")
        self.store(instruction.result)

    def compare(self, operation):
        yes = object()
        done = object()
        self.code.jump(operation, yes)
        self.code.constant(0)
        self.code.jump("goto_w", done)
        self.code.mark(yes)
        self.code.constant(1)
        self.code.mark(done)

    def tuple_get(self, source, destination):
        if self.function.types[source] == "tuple":
            self.code.emit("iaload")
        else:
            self.code.emit("aaload")
            if self.function.types[destination] == "int":
                self.code.class_operand("checkcast", INTEGER)
                self.code.invoke("invokevirtual", INTEGER, "intValue", "()I")
            else:
                self.code.class_operand("checkcast", ARRAY)

    def return_values(self, operands):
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
            self.code.emit("newarray", b"\x0a")  # T_INT

        for index, (operand, value_type) in enumerate(zip(operands, self.function.return_types)):
            self.code.emit("dup")
            self.code.constant(index)
            self.load(operand)
            if mixed and value_type == "int":
                self.code.invoke("invokestatic", INTEGER, "valueOf", f"(I)L{INTEGER};")
            self.code.emit("aastore" if mixed else "iastore")
        self.code.emit("areturn")


def emit_class(functions, class_name: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", class_name) or class_name == ARRAY:
        raise ValueError(f"недопустимое имя JVM-класса: {class_name!r}")
    class_file = ClassFile(class_name)
    signatures = {function.name: method_descriptor(function) for function in functions}
    for function in functions:
        emitter = MethodEmitter(function, class_name, signatures, class_file.pool)
        code, max_stack, max_locals = emitter.emit()
        class_file.add_method(function.name, signatures[function.name], code, max_stack, max_locals)
    return class_file.to_bytes()
