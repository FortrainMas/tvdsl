from collections import defaultdict
from dataclasses import dataclass

ASCII_SIZE = 128


@dataclass
class DFA:
    transitions: list[list[int]]
    accepting: list[str | None]
    start: int
    trap: int

    def step(self, state: int, character: str) -> int:
        code = ord(character)
        if code >= ASCII_SIZE:
            return self.trap
        return self.transitions[state][code]

    def minimize(self) -> "DFA":
        """Уточняет разбиение по Хопкрофту, сохраняя вид каждого токена."""
        state_count = len(self.transitions)
        incoming = [[[] for _ in range(state_count)] for _ in range(ASCII_SIZE)]
        for source, row in enumerate(self.transitions):
            for code, target in enumerate(row):
                incoming[code][target].append(source)

        by_token = defaultdict(set)
        for state, token in enumerate(self.accepting):
            by_token[token].add(state)
        groups = list(by_token.values())
        group_of = [0] * state_count
        for group, members in enumerate(groups):
            for state in members:
                group_of[state] = group

        pending = set(range(len(groups)))
        while pending:
            splitter = groups[pending.pop()]
            for sources_by_target in incoming:
                affected = defaultdict(set)
                for target in splitter:
                    for source in sources_by_target[target]:
                        affected[group_of[source]].add(source)
                for group, inside in affected.items():
                    outside = groups[group] - inside
                    if not outside:
                        continue
                    groups[group] = outside
                    new_group = len(groups)
                    groups.append(inside)
                    for state in inside:
                        group_of[state] = new_group

                    if group in pending or len(inside) <= len(outside):
                        pending.add(new_group)
                    else:
                        pending.add(group)

        transitions = []
        accepting = []
        for members in groups:
            representative = min(members)
            transitions.append([group_of[target] for target in self.transitions[representative]])
            accepting.append(self.accepting[representative])
        return DFA(transitions, accepting, group_of[self.start], group_of[self.trap])
