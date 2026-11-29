from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


DEFAULT_GRAMMAR = Path(__file__).with_name("grammar.txt")


@dataclass(frozen=True)
class Production:
    name: str
    symbols: tuple[str, ...]
    action: str | None


@dataclass
class Grammar:
    start: str
    productions: dict[str, list[Production]]
    table: dict[str, dict[str, Production]]
    labels: dict[str, str]
    recovery: dict[str, frozenset[str]]


def first_of(symbols, first, nullable) -> tuple[set[str], bool]:
    """Returns FIRST for a sequence and whether the sequence can derive the empty string."""
    tokens = set()
    for symbol in symbols:
        if symbol not in first:
            tokens.add(symbol)
            return tokens, False
        tokens.update(first[symbol])
        if symbol not in nullable:
            return tokens, False
    return tokens, True


def predict_table(productions, start, preferred) -> dict[str, dict[str, Production]]:
    first = {name: set() for name in productions}
    follow = {name: set() for name in productions}
    nullable = set()
    changed = True
    while changed:
        changed = False
        for name, alternatives in productions.items():
            for rule in alternatives:
                tokens, empty = first_of(rule.symbols, first, nullable)
                if not tokens <= first[name]:
                    first[name].update(tokens)
                    changed = True
                if empty and name not in nullable:
                    nullable.add(name)
                    changed = True
    for name, tokens in first.items():
        if not tokens and name not in nullable:
            raise ValueError(f"{name}: rule cannot derive a sequence of tokens")

    follow[start].add("EOF")
    changed = True
    while changed:
        changed = False
        for name, alternatives in productions.items():
            for rule in alternatives:
                for index, symbol in enumerate(rule.symbols):
                    if symbol not in follow:
                        continue
                    tokens, empty = first_of(rule.symbols[index + 1:], first, nullable)
                    if empty:
                        tokens.update(follow[name])
                    if not tokens <= follow[symbol]:
                        follow[symbol].update(tokens)
                        changed = True

    table = {name: {} for name in productions}
    for name, alternatives in productions.items():
        for rule in alternatives:
            tokens, empty = first_of(rule.symbols, first, nullable)
            if empty:
                tokens.update(follow[name])
            for token in sorted(tokens):
                existing = table[name].get(token)
                if existing is None:
                    table[name][token] = rule
                elif (name, token) in preferred and bool(existing.symbols) != bool(rule.symbols):
                    # Attach a dangling else to the nearest if.
                    if rule.symbols:
                        table[name][token] = rule
                else:
                    raise ValueError(f"LL(1) conflict in rule {name} on {token}")
    return table


def read_grammar(path: str | Path = DEFAULT_GRAMMAR, *, terminals=None) -> Grammar:
    path = Path(path)
    productions = defaultdict(list)
    preferred = set()
    labels = {}
    recovery = {}
    for number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("%"):
            directive, name, *args = line.split()
            if directive == "%prefer" and len(args) == 1:
                preferred.add((name, args[0]))
            elif directive == "%label" and args:
                labels[name] = " ".join(args)
            elif directive == "%recover" and args:
                recovery[name] = frozenset(args)
            else:
                raise ValueError(f"{path}:{number}: invalid grammar directive")
            continue

        name, equals, body = line.partition("=")
        name = name.strip()
        if not equals or not name.isidentifier() or name.isupper():
            raise ValueError(f"{path}:{number}: expected a rule name followed by '='")
        symbols, arrow, action = body.partition("->")
        action = action.strip() if arrow else None
        if arrow and not action.isidentifier():
            raise ValueError(f"{path}:{number}: invalid action name")
        productions[name].append(Production(name, tuple(symbols.split()), action))
    if not productions:
        raise ValueError(f"{path}: no grammar rules")

    for alternatives in productions.values():
        for rule in alternatives:
            for symbol in rule.symbols:
                if symbol in productions:
                    continue
                known = symbol.isupper() if terminals is None else symbol in terminals
                if not known:
                    raise ValueError(f"{path}: {rule.name}: unknown symbol {symbol}")

    start = next(iter(productions))
    return Grammar(start, dict(productions), predict_table(productions, start, preferred), labels, recovery)
