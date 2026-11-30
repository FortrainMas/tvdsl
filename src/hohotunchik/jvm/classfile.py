from collections.abc import Hashable
from struct import pack, pack_into


class ConstantPool:
    def __init__(self) -> None:
        self.entries: list[bytes] = []
        self.index: dict[bytes, int] = {}

    def add(self, tag: int, payload: bytes) -> int:
        """Return the one-based index of the encoded entry."""
        entry = bytes([tag]) + payload
        if entry not in self.index:
            self.entries.append(entry)
            self.index[entry] = len(self.entries)
        return self.index[entry]

    def utf8(self, value: str) -> int:
        # Funny identifiers, runtime names, and descriptors use ASCII.
        data = value.encode("ascii")
        return self.add(1, pack(">H", len(data)) + data)

    def integer(self, value: int) -> int:
        return self.add(3, pack(">i", value))

    def class_ref(self, name: str) -> int:
        return self.add(7, pack(">H", self.utf8(name)))

    def method_ref(self, owner: str, name: str, descriptor: str) -> int:
        """Return the constant pool index of a method reference."""
        signature = self.add(12, pack(">HH", self.utf8(name), self.utf8(descriptor)))
        return self.add(10, pack(">HH", self.class_ref(owner), signature))

    def to_bytes(self) -> bytes:
        if len(self.entries) >= 65535:
            raise ValueError("JVM constant pool limit exceeded")
        return pack(">H", len(self.entries) + 1) + b"".join(self.entries)


class ClassFile:
    def __init__(self, name: str) -> None:
        self.pool = ConstantPool()
        self.class_index = self.pool.class_ref(name)
        self.super_index = self.pool.class_ref("java/lang/Object")
        self.code_index = self.pool.utf8("Code")
        self.methods: list[bytes] = []

    def add_method(
        self,
        name: str,
        descriptor: str,
        code: bytes,
        max_stack: int,
        max_locals: int,
    ) -> None:
        method_name = self.pool.utf8(name)
        signature = self.pool.utf8(descriptor)
        method = pack(">HHHH", 0x0009, method_name, signature, 1)  # public static
        contents = pack(">HHI", max_stack, max_locals, len(code)) + code + pack(">HH", 0, 0)
        attribute = pack(">HI", self.code_index, len(contents)) + contents
        self.methods.append(method + attribute)

    def to_bytes(self) -> bytes:
        # Class file version 49 lets the JVM infer types during verification.
        header = pack(">IHH", 0xCAFEBABE, 0, 49)
        class_info = pack(">HHHHHH", 0x0031, self.class_index, self.super_index, 0, 0, len(self.methods))
        return header + self.pool.to_bytes() + class_info + b"".join(self.methods) + pack(">H", 0)


OPCODE = {
    "aconst_null": 0x01, "bipush": 0x10, "sipush": 0x11, "ldc_w": 0x13,
    "iload": 0x15, "aload": 0x19, "iaload": 0x2E, "aaload": 0x32,
    "istore": 0x36, "astore": 0x3A, "iastore": 0x4F, "aastore": 0x53,
    "dup": 0x59, "iadd": 0x60, "isub": 0x64, "imul": 0x68, "idiv": 0x6C,
    "ineg": 0x74, "ixor": 0x82, "ifeq": 0x99,
    "if_icmpeq": 0x9F, "if_icmpne": 0xA0, "if_icmplt": 0xA1,
    "if_icmpge": 0xA2, "if_icmpgt": 0xA3, "if_icmple": 0xA4,
    "ireturn": 0xAC, "areturn": 0xB0, "invokevirtual": 0xB6, "invokestatic": 0xB8,
    "newarray": 0xBC, "anewarray": 0xBD, "checkcast": 0xC0, "wide": 0xC4, "goto_w": 0xC8,
}


class Bytecode:
    def __init__(self, pool: ConstantPool) -> None:
        self.pool = pool
        self.code = bytearray()
        self.labels: dict[Hashable, int] = {}
        self.branches: list[tuple[int, Hashable, int]] = []

    def emit(self, operation: str, operands: bytes = b"") -> None:
        self.code.append(OPCODE[operation])
        self.code.extend(operands)

    def mark(self, label: Hashable) -> None:
        self.labels[label] = len(self.code)

    def jump(self, operation: str, label: Hashable) -> None:
        size = 4 if operation == "goto_w" else 2
        self.branches.append((len(self.code), label, size))
        self.emit(operation, bytes(size))

    def constant(self, value: int) -> None:
        if -1 <= value <= 5:
            self.code.append(0x03 + value)  # iconst_m1 … iconst_5
        elif -128 <= value <= 127:
            self.emit("bipush", pack(">b", value))
        elif -32768 <= value <= 32767:
            self.emit("sipush", pack(">h", value))
        else:
            self.emit("ldc_w", pack(">H", self.pool.integer(value)))

    def local(self, operation: str, slot: int) -> None:
        if slot <= 255:
            self.emit(operation, bytes([slot]))
        else:
            self.emit("wide", pack(">BH", OPCODE[operation], slot))

    def invoke(self, operation: str, owner: str, method: str, descriptor: str) -> None:
        index = self.pool.method_ref(owner, method, descriptor)
        self.emit(operation, pack(">H", index))

    def class_operand(self, operation: str, name: str) -> None:
        self.emit(operation, pack(">H", self.pool.class_ref(name)))

    def finish(self) -> bytes:
        if len(self.code) >= 65536:
            raise ValueError("JVM method bytecode exceeds 65535 bytes")
        for start, target, size in self.branches:
            offset = self.labels[target] - start
            pack_into(">i" if size == 4 else ">h", self.code, start + 1, offset)
        return bytes(self.code)
