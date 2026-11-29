from pathlib import Path

from .builder import build_dfa, read_rules
from .lexer import Diagnostic, Lexer, Token


DEFAULT_RULES = Path(__file__).with_name("tokens.txt")


def build_lexer(path: str | Path = DEFAULT_RULES) -> Lexer:
    rules = read_rules(Path(path))
    dfa = build_dfa(rules)
    labels = {name: repr(pattern.replace("\\", "")) for name, pattern in rules.items()}
    labels.update(IDENT="an identifier", INT="an integer", EOF="end of file")
    return Lexer(dfa.minimize(), labels)
