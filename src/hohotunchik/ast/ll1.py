from dataclasses import dataclass
from typing import Any

from ..lexer import Diagnostic, Token
from .read_grammar import Grammar, Production


class ParseError(ValueError):
    def __init__(self, token: Token, message: str) -> None:
        super().__init__(message)
        self.diagnostic = Diagnostic(token.line, token.col, message)


@dataclass
class Reduction:
    rule: Production
    value_start: int
    token_start: int


class LL1Parser[Result]:
    def __init__(self, grammar: Grammar, labels: dict[str, str], actions: object) -> None:
        self.grammar = grammar
        self.labels = labels
        self.actions = {}
        self.empty_rules = {}

        for alternatives in grammar.productions.values():
            for rule in alternatives:
                if not rule.symbols:
                    self.empty_rules[rule.name] = rule
                if rule.action and rule.action not in self.actions:
                    action = getattr(actions, rule.action, None)
                    if not callable(action):
                        raise ValueError(f"{rule.name}: unknown action {rule.action}")
                    self.actions[rule.action] = action

    def parse(self, tokens: list[Token]) -> tuple[Result | None, list[Diagnostic]]:
        if not tokens or tokens[-1].kind != "EOF":
            raise ValueError("the token list must end with EOF")
        pending: list[str | Reduction] = [self.grammar.start]
        values: list[Any] = []
        diagnostics = []
        pos = 0
        while pending:
            task = pending.pop()
            token = tokens[pos]
            try:
                if isinstance(task, Reduction):
                    arguments = values[task.value_start:]
                    del values[task.value_start:]
                    if task.rule.action:
                        action = self.actions[task.rule.action]
                        value = action(tokens[task.token_start], *arguments)
                    elif len(arguments) == 1:
                        value = arguments[0]
                    else:
                        value = tuple(arguments) if arguments else None
                    values.append(value)
                elif task in self.grammar.table:
                    rule = self.grammar.table[task].get(token.kind)
                    if rule is None:
                        # Skip the optional part so the next required symbol can report the error,
                        # even when the lookahead is outside FOLLOW.
                        rule = self.empty_rules.get(task)
                    if rule is None:
                        expected = self.grammar.labels.get(task)
                        if expected is None:
                            expected = " or ".join(self.label(kind) for kind in self.grammar.table[task])
                        raise self.unexpected(token, expected)
                    pending.append(Reduction(rule, len(values), pos))
                    pending.extend(reversed(rule.symbols))
                else:
                    if token.kind != task:
                        raise self.unexpected(token, self.label(task))
                    values.append(token)
                    if pos < len(tokens) - 1:
                        pos += 1
            except ParseError as error:
                diagnostics.append(error.diagnostic)
                next_pos = self.recover(tokens, pos, pending, values)
                if next_pos is None:
                    return None, diagnostics
                pos = next_pos

        if tokens[pos].kind != "EOF":
            diagnostics.append(self.unexpected(tokens[pos], self.label("EOF")).diagnostic)
        return values[0], diagnostics

    def label(self, kind: str) -> str:
        return self.labels.get(kind, kind)

    def unexpected(self, token: Token, expected: str) -> ParseError:
        actual = self.label("EOF") if token.kind == "EOF" else repr(token.text)
        return ParseError(token, f"expected {expected}, found {actual}")

    def recover(self, tokens, pos, pending, values) -> int | None:
        while pending:
            task = pending.pop()
            if isinstance(task, Reduction) and task.rule.name in self.grammar.recovery:
                del values[task.value_start:]
                values.append(None)
                stop = self.grammar.recovery[task.rule.name]
                return self.skip_statement(tokens, pos, stop)
        return None

    @staticmethod
    def skip_statement(tokens, pos, stop) -> int:
        depth = 0
        while tokens[pos].kind != "EOF":
            kind = tokens[pos].kind
            if depth == 0 and kind in stop:
                break
            pos += 1
            if kind == "LBRACE":
                depth += 1
            elif kind == "RBRACE" and depth:
                depth -= 1
                if depth == 0:
                    break
            elif kind == "SEMI" and depth == 0:
                break
        return pos
