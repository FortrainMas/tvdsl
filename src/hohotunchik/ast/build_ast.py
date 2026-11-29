from collections import deque
from typing import Any, Literal, TypedDict

from .ll1 import ParseError


type ASTNode = dict[str, Any]


class ProgramAST(TypedDict):
    node: Literal["program"]
    items: list[ASTNode]


def node(kind, token, **fields) -> ASTNode:
    return {"node": kind, **fields, "line": token.line, "col": token.col}


def binary(operator, left, right) -> ASTNode:
    spelling = "->" if operator.kind == "ARROW" else operator.text
    return node("binop", operator, op=spelling, left=left, right=right)


class AstBuilder:
    """Builds AST nodes from the parsed values specified in grammar.txt."""

    def sequence(self, start):
        return deque()

    def prepend(self, start, first, rest):
        if first is not None:
            rest.appendleft(first)
        return rest

    def prepend_after_separator(self, start, separator, first, rest):
        return self.prepend(start, first, rest)

    def prepend_index(self, start, opening, index, closing, rest):
        return self.prepend(start, index, rest)

    def prepend_binary(self, start, operator, operand, rest):
        return self.prepend(start, (operator, operand), rest)

    def second(self, start, first, value, *rest):
        return value

    def program(self, start, items, eof) -> ProgramAST:
        return {"node": "program", "items": list(items)}

    def item(self, start, keyword, name, opening, params, closing, body) -> ASTNode:
        kind, fields = body
        return node(kind, name, name=name.text, params=list(params), **fields)

    def formula_body(self, start, arrow, expr, semicolon):
        return "formula", {"body": expr}

    def function_body(self, start, requires, keyword, first_return, returns, ensures, uses, body):
        return "function", {
            "requires": requires,
            "returns": [first_return, *returns],
            "ensures": ensures,
            "uses": list(uses),
            "body": body,
        }

    def uses(self, start, keyword, first, rest):
        return self.prepend(start, first, rest)

    def array_type(self, start, opening, closing):
        return "int[]"

    def type(self, start, keyword, array):
        return array or "int"

    def variable_definition(self, start, name, colon, type_name):
        return self.local_definition(start, name, type_name)

    def local_definition(self, start, name, type_name):
        return {"name": name.text, "type": type_name, "line": name.line, "col": name.col}

    def conditional(self, start, keyword, opening, condition, closing, then, other) -> ASTNode:
        return node("if", keyword, cond=condition, then=then, **{"else": other})

    def loop(self, start, keyword, opening, condition, closing, invariant, body) -> ASTNode:
        return node("while", keyword, cond=condition, invariant=invariant, body=body)

    def assertion(self, start, keyword, condition, semicolon) -> ASTNode:
        return node(keyword.text, keyword, cond=condition)

    def block(self, start, opening, statements, closing) -> ASTNode:
        return node("block", opening, body=list(statements))

    def assign_one(self, start, equals, expr, semicolon):
        return [], [], expr

    def require_call(self, start, expr):
        if expr["node"] != "call":
            raise ParseError(start, "assignment to multiple variables requires a function call")
        return expr

    def assign_many(self, start, comma, second, rest, equals, expr, semicolon):
        return [second, *rest], [], expr

    def assign_index(self, start, opening, first, closing, indices, equals, expr, semicolon):
        return [], [first, *indices], expr

    def assignment(self, start, name, suffix) -> ASTNode:
        more_targets, indices, value = suffix
        targets = [name.text]
        targets.extend(target.text for target in more_targets)
        if indices:
            value = self.update_array(name, indices, value)
        return node("assign", name, targets=targets, value=value)

    def update_array(self, name, indices, value) -> ASTNode:
        array = node("var", name, name=name.text)
        indexed_arrays = [array]
        for index in indices[:-1]:
            array = node("index", name, array=array, index=index)
            indexed_arrays.append(array)
        for array, index in reversed(list(zip(indexed_arrays, indices))):
            value = node("call", name, name="set", args=[array, index, value], sugar=True)
        return value

    def expression(self, start, left, tail) -> ASTNode:
        if tail is None:
            return left
        operator, right = tail
        return binary(operator, left, right)

    def binary_tail(self, start, operator, operand):
        return operator, operand

    def infix_chain(self, start, left, rest) -> ASTNode:
        for operator, right in rest:
            left = binary(operator, left, right)
        return left

    def unary(self, start, operator, operand) -> ASTNode:
        kind = "neg" if operator.kind == "MINUS" else "not"
        return node(kind, operator, arg=operand)

    def integer(self, start, token) -> ASTNode:
        return node("int", token, value=int(token.text))

    def boolean(self, start, token) -> ASTNode:
        return node("bool", token, value=(token.kind == "KW_TRUE"))

    def quantifier(self, start, keyword, opening, variable, pipe, body, closing) -> ASTNode:
        return node(keyword.text, keyword, var=variable, body=body)

    def builtin_call(self, start, name, opening, args, closing) -> ASTNode:
        return node("call", name, name=name.text, args=list(args))

    def call_suffix(self, start, opening, args, closing):
        return "call", args

    def index_suffix(self, start, indices):
        return "index", indices

    def named_expression(self, start, name, suffix) -> ASTNode:
        kind, values = suffix
        if kind == "call":
            return node("call", name, name=name.text, args=list(values))
        value = node("var", name, name=name.text)
        for index in values:
            value = node("index", name, array=value, index=index)
        return value
