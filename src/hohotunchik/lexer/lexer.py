from dataclasses import dataclass

from ..commons.dfa import DFA


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    line: int
    col: int


@dataclass(frozen=True, order=True)
class Diagnostic:
    line: int
    col: int
    message: str

    def __str__(self) -> str:
        return f"{self.line}:{self.col}: {self.message}"


class Lexer:
    def __init__(self, dfa: DFA, labels: dict[str, str]) -> None:
        self.dfa = dfa
        self.labels = labels

    def longest_match(self, text: str, pos: int) -> tuple[str, int]:
        state = self.dfa.start
        kind, end = "ERROR", pos + 1
        for index in range(pos, len(text)):
            state = self.dfa.step(state, text[index])
            if state == self.dfa.trap:
                break
            accepted = self.dfa.accepting[state]
            if accepted is not None:
                kind, end = accepted, index + 1
        return kind, end

    def tokenize(self, text: str) -> tuple[list[Token], list[Diagnostic]]:
        tokens = []
        errors = []
        pos, line, col = 0, 1, 1
        while pos < len(text):
            kind, end = self.longest_match(text, pos)
            if kind == "COMMENT":
                # The DFA recognizes the comment prefix. The rest of the line can contain Unicode.
                newline = text.find("\n", end)
                end = len(text) if newline < 0 else newline
            lexeme = text[pos:end]
            if kind == "ERROR" and lexeme == "→" and "ARROW" in self.labels:
                kind = "ARROW"
            if kind == "ERROR":
                errors.append(Diagnostic(line, col, f"unrecognized character {lexeme!r}"))
            elif kind == "BAD_INT":
                errors.append(Diagnostic(line, col, f"integer literal with a leading zero: {lexeme!r}"))
                tokens.append(Token("INT", lexeme, line, col))
            elif kind not in ("WS", "COMMENT"):
                tokens.append(Token(kind, lexeme, line, col))

            newlines = lexeme.count("\n")
            if newlines:
                line += newlines
                col = len(lexeme) - lexeme.rfind("\n")
            else:
                col += len(lexeme)
            pos = end

        tokens.append(Token("EOF", "", line, col))
        return tokens, errors
