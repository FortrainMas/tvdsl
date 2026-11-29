from ..ast.build_ast import ASTNode, ProgramAST
from .model import BasicBlock, Function, Instruction, Operand, int32, return_type


class FunctionBuilder:
    def __init__(self, node: ASTNode) -> None:
        params = tuple(param["name"] for param in node["params"])
        returns = tuple(result["name"] for result in node["returns"])
        variables = node["params"] + node["returns"] + node["locals"]
        types = {variable["name"]: variable["type"] for variable in variables}
        self.function = Function(node["name"], params, returns, types, [])
        self.block = self.new_block("entry")
        self.label_count = 0
        self.temp_count = 0

    def new_block(self, label: str) -> BasicBlock:
        block = BasicBlock(label, [])
        self.function.blocks.append(block)
        return block

    def new_label(self, prefix: str) -> str:
        self.label_count += 1
        return f"{prefix}_{self.label_count}"

    def temp(self, type_name: str) -> str:
        self.temp_count += 1
        name = f"%{self.temp_count}"
        self.function.types[name] = type_name
        return name

    def emit(
        self,
        op: str,
        result: str | None = None,
        operands: tuple[Operand, ...] = (),
        targets: tuple[str, ...] = (),
        callee: str | None = None,
    ) -> None:
        self.block.instructions.append(Instruction(op, result, operands, targets, callee))

    def jump(self, target: str) -> None:
        self.emit("jump", targets=(target,))

    def branch(self, condition: Operand, yes: str, no: str) -> None:
        self.emit("branch", operands=(condition,), targets=(yes, no))

    def begin(self, label: str) -> None:
        self.block = self.new_block(label)

    def lower(self, node: ASTNode) -> Function:
        self.statement(node["body"])
        self.emit("return", operands=self.function.returns)
        return self.function

    def statement(self, node: ASTNode) -> None:
        kind = node["node"]
        if kind == "block":
            for child in node["body"]:
                self.statement(child)
        elif kind == "assign":
            self.assignment(node)
        elif kind == "if":
            self.conditional(node)
        elif kind == "while":
            self.loop(node)
        elif kind not in ("assert", "assume"):
            raise ValueError(f"unsupported statement {kind}")

    def assignment(self, node: ASTNode) -> None:
        value = self.expression(node["value"])
        targets = node["targets"]
        if len(targets) == 1:
            self.emit("move", targets[0], (value,))
            return

        for index, target in enumerate(targets):
            self.emit("tuple_get", target, (value, index))

    def conditional(self, node: ASTNode) -> None:
        yes = self.new_label("then")
        join = self.new_label("end_if")
        other = node["else"]
        no = self.new_label("else") if other is not None else join
        self.branch(self.expression(node["cond"]), yes, no)

        self.begin(yes)
        self.statement(node["then"])
        self.jump(join)
        if other is not None:
            self.begin(no)
            self.statement(other)
            self.jump(join)
        self.begin(join)

    def loop(self, node: ASTNode) -> None:
        test = self.new_label("while_test")
        body = self.new_label("while_body")
        exit_label = self.new_label("end_while")
        self.jump(test)

        self.begin(test)
        self.branch(self.expression(node["cond"]), body, exit_label)
        self.begin(body)
        self.statement(node["body"])
        self.jump(test)
        self.begin(exit_label)

    def expression(self, node: ASTNode) -> Operand:
        """Emit instructions and return the value as an integer or a variable name."""
        kind = node["node"]
        if kind == "int" or kind == "bool":
            return int32(int(node["value"]))
        if kind == "var":
            return node["name"]

        if kind == "binop" and node["op"] in ("and", "or", "->"):
            return self.logical(node)
        if kind == "call":
            return self.call(node)

        result = self.temp(node["type"])
        if kind in ("neg", "not"):
            self.emit(kind, result, (self.expression(node["arg"]),))
        elif kind == "binop":
            left = self.expression(node["left"])
            right = self.expression(node["right"])
            self.emit(node["op"], result, (left, right))
        elif kind == "index":
            array = self.expression(node["array"])
            index = self.expression(node["index"])
            self.emit("get", result, (array, index))
        else:
            raise ValueError(f"unsupported expression {kind}")
        return result

    def logical(self, node: ASTNode) -> str:
        left = self.expression(node["left"])
        right = self.new_label("logic_right")
        short = self.new_label("logic_short")
        join = self.new_label("logic_end")
        result = self.temp("bool")
        op = node["op"]
        if op == "or":
            self.branch(left, short, right)
        else:
            self.branch(left, right, short)

        self.begin(short)
        self.emit("move", result, (int(op != "and"),))
        self.jump(join)
        self.begin(right)
        self.emit("move", result, (self.expression(node["right"]),))
        self.jump(join)
        self.begin(join)
        return result

    def call(self, node: ASTNode) -> str:
        arguments = tuple(self.expression(arg) for arg in node["args"])
        type_name = node["type"]
        if isinstance(type_name, list):
            type_name = return_type(tuple(type_name))
        result = self.temp(type_name)
        if node.get("sugar"):
            self.emit("with", result, arguments)
        elif node["name"] == "length":
            self.emit("length", result, arguments)
        else:
            self.emit("call", result, arguments, callee=node["name"])
        return result


def lower(ast: ProgramAST) -> list[Function]:
    functions = []
    for item in ast["items"]:
        if item["node"] == "function":
            functions.append(FunctionBuilder(item).lower(item))
    return functions
