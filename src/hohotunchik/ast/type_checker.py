from ..lexer import Diagnostic
from .build_ast import ProgramAST

INT, ARRAY, BOOL, UNKNOWN = "int", "int[]", "bool", "?"


class TypeChecker:
    def __init__(self) -> None:
        self.errors = []
        self.functions = {}
        self.scopes = []
        self.in_predicate = False

    def error(self, node, msg):
        self.errors.append(Diagnostic(node["line"], node["col"], msg))

    def lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def declare(self, var, kind):
        if self.lookup(var["name"]):
            self.error(var, f"name {var['name']} is already declared")
        else:
            self.scopes[-1][var["name"]] = {"type": var["type"], "kind": kind}

    def program(self, ast: ProgramAST) -> None:
        for item in ast["items"]:
            if item["name"] in self.functions:
                self.error(item, f"{item['name']} is already declared")
            else:
                self.functions[item["name"]] = item
        for item in ast["items"]:
            if item["node"] == "formula":
                self.formula(item)
            else:
                self.function(item)

    def formula(self, node):
        self.scopes = [{}]
        for param in node["params"]:
            self.declare(param, "param")
        self.predicate(node["body"])

    def function(self, node):
        self.scopes = [{}]
        for param in node["params"]:
            self.declare(param, "param")
        self.predicate(node["requires"])
        for result in node["returns"]:
            self.declare(result, "return")
        self.predicate(node["ensures"])
        for local in node["uses"]:
            self.declare(local, "local")
        self.statement(node["body"])
        for local in node["uses"]:
            if self.lookup(local["name"])["type"] is None:
                self.error(local, f"cannot infer the type of {local['name']} without an assignment")
        variables = self.scopes[0].items()
        node["locals"] = [{"name": name, "type": var["type"]} for name, var in variables if var["kind"] == "local"]

    def predicate(self, node):
        if node is not None:
            self.in_predicate = True
            self.expect(node, BOOL, "predicate")
            self.in_predicate = False

    def statement(self, node):
        kind = node["node"]
        if kind == "block":
            for child in node["body"]:
                self.statement(child)
        elif kind == "if":
            self.expect(node["cond"], BOOL, "if condition")
            self.statement(node["then"])
            if node["else"] is not None:
                self.statement(node["else"])
        elif kind == "while":
            self.expect(node["cond"], BOOL, "while condition")
            self.predicate(node["invariant"])
            self.statement(node["body"])
        elif kind in ("assert", "assume"):
            self.predicate(node["cond"])
        else:
            self.assign(node)

    def assign(self, node):
        targets, value = node["targets"], node["value"]
        if len(set(targets)) < len(targets):
            self.error(node, "the same variable appears twice on the left of '='")
        if value["node"] == "call":
            types = self.call(value)
        else:
            var = self.lookup(targets[0])
            types = [self.expr(value, var["type"] if var else None)]
        if len(types) != len(targets):
            if types != [UNKNOWN]:
                self.error(node, f"{value['name']} returns {len(types)} values for {len(targets)} assignment targets")
            types = [UNKNOWN] * len(targets)
        for name, type_ in zip(targets, types):
            self.store(node, name, type_)

    def store(self, node, name, type_):
        if type_ == BOOL:
            self.error(node["value"], f"cannot assign a boolean value to {name}: variables cannot have type bool")
            type_ = UNKNOWN
        var = self.lookup(name)
        if var is None:
            self.scopes[-1][name] = {"type": type_, "kind": "local"}
        elif var["kind"] == "param":
            self.error(node, f"parameter {name} is read-only")
        elif var["type"] in (None, UNKNOWN):
            var["type"] = type_
        elif type_ not in (var["type"], UNKNOWN):
            self.error(node, f"cannot assign a value of type {type_} to {name} of type {var['type']}")

    def expect(self, node, want, what):
        got = self.expr(node, want)
        if got not in (want, UNKNOWN):
            self.error(node, f"{what}: expected {want}, got {got}")

    def expr(self, node, want=None) -> str:
        kind = node["node"]
        if kind == "int":
            result = INT
        elif kind == "bool":
            result = BOOL
        elif kind == "var":
            result = self.variable(node, want)
        elif kind == "neg":
            self.expect(node["arg"], INT, "unary minus")
            result = INT
        elif kind == "not":
            self.expect(node["arg"], BOOL, "not")
            result = BOOL
        elif kind == "binop":
            result = self.binop(node)
        elif kind == "index":
            self.expect(node["array"], ARRAY, "array access")
            self.expect(node["index"], INT, "array index")
            result = INT
        elif kind == "call":
            result = self.single_value(node)
        else:
            result = self.quantifier(node)
        node["type"] = result
        return result

    def variable(self, node, want) -> str:
        name = node["name"]
        var = self.lookup(name)
        if var is None:
            self.error(node, f"name {name} is undeclared or used before its first assignment")
            return UNKNOWN
        if var["type"] is None:
            if want in (INT, ARRAY):
                var["type"] = want
            else:
                self.error(node, f"cannot infer the type of {name} because it is read before its first assignment")
                var["type"] = UNKNOWN
        return var["type"]

    def binop(self, node) -> str:
        op = node["op"]
        operand = BOOL if op in ("and", "or", "->") else INT
        self.expect(node["left"], operand, f"operator {op}")
        self.expect(node["right"], operand, f"operator {op}")
        return INT if op in ("+", "-", "*", "/") else BOOL

    def single_value(self, node) -> str:
        types = self.call(node)
        if len(types) > 1:
            self.error(node, f"{node['name']} returns {len(types)} values, but this expression needs one")
            return UNKNOWN
        return types[0]

    def call(self, node) -> list[str]:
        name, args = node["name"], node["args"]
        what = [f"argument {i} to {name}" for i in range(1, len(args) + 1)]
        if node.get("sugar"):
            params, types = [ARRAY, INT, INT], [ARRAY]
            what = ["array update", "array index", "array element value"]
        elif name == "length":
            params, types = [ARRAY], [INT]
        elif name not in self.functions:
            self.error(node, f"unknown function {name}")
            params, types = None, [UNKNOWN]
        elif self.functions[name]["node"] == "formula":
            params, types = self.signature(name), [BOOL]
            if not self.in_predicate:
                self.error(node, f"formula {name} can only be used in predicates")
                types = [UNKNOWN]
        else:
            params = self.signature(name)
            types = [result["type"] for result in self.functions[name]["returns"]]
        if params is None or len(args) != len(params):
            if params is not None:
                self.error(node, f"{name}: expected {len(params)} arguments, got {len(args)}")
            for arg in args:
                self.expr(arg)
        else:
            for arg, param, label in zip(args, params, what):
                self.expect(arg, param, label)
        if node.get("sugar") and args[0]["type"] != ARRAY:
            types = [UNKNOWN]
        node["type"] = types[0] if len(types) == 1 else types
        return types

    def signature(self, name) -> list[str]:
        return [param["type"] for param in self.functions[name]["params"]]

    def quantifier(self, node) -> str:
        if not self.in_predicate:
            self.error(node, f"quantifier {node['node']} can only be used in predicates")
        self.scopes.append({})
        self.declare(node["var"], "bound")
        self.expect(node["body"], BOOL, f"{node['node']} body")
        self.scopes.pop()
        return BOOL
