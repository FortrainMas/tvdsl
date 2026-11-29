from pathlib import Path

from ...commons.dfa import ASCII_SIZE, DFA
from .regex import NFA, RegexParser


def read_rules(path: Path) -> dict[str, str]:
    rules = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split(maxsplit=1)
        if len(fields) != 2 or fields[0] in rules:
            raise ValueError(f"{path}:{number}: expected a unique token name and a regular expression")
        name, pattern = fields
        rules[name] = pattern
    if not rules:
        raise ValueError(f"{path}: no token rules")
    return rules


def epsilon_closure(nfa: NFA, states: set[int]) -> frozenset[int]:
    closure = set(states)
    pending = list(states)
    while pending:
        state = pending.pop()
        for target in nfa.epsilon[state]:
            if target not in closure:
                closure.add(target)
                pending.append(target)
    return frozenset(closure)


def build_dfa(rules: dict[str, str]) -> DFA:
    nfa = NFA()
    start = nfa.new_state()
    for priority, (name, pattern) in enumerate(rules.items()):
        try:
            first, last = RegexParser(nfa, pattern).parse()
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from error
        nfa.epsilon[start].append(first)
        nfa.accepting[last] = priority

    first_subset = epsilon_closure(nfa, {start})
    if any(state in nfa.accepting for state in first_subset):
        raise ValueError("a token rule matches the empty string")

    names = list(rules)
    trap = frozenset()
    subsets = [first_subset, trap]
    number = {first_subset: 0, trap: 1}
    transitions = []
    accepting = []
    for subset in subsets:
        priorities = [nfa.accepting[state] for state in subset if state in nfa.accepting]
        accepting.append(names[min(priorities)] if priorities else None)

        moves = [move for state in subset for move in nfa.transitions[state]]
        row = []
        for code in range(ASCII_SIZE):
            character = chr(code)
            reached = {target for characters, target in moves if character in characters}
            target = epsilon_closure(nfa, reached)
            if target not in number:
                number[target] = len(subsets)
                subsets.append(target)
            row.append(number[target])
        transitions.append(row)

    return DFA(transitions, accepting, start=0, trap=1)
