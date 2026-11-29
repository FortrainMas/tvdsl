from ...commons.dfa import ASCII_SIZE


class NFA:
    def __init__(self) -> None:
        self.epsilon: list[list[int]] = []
        self.transitions: list[list[tuple[frozenset[str], int]]] = []
        self.accepting: dict[int, int] = {}

    def new_state(self) -> int:
        self.epsilon.append([])
        self.transitions.append([])
        return len(self.epsilon) - 1


ESCAPES = {"n": "\n", "t": "\t", "r": "\r"}


class RegexParser:
    """Parses a regular expression and builds an NFA fragment using Thompson's construction."""

    def __init__(self, nfa: NFA, text: str) -> None:
        self.nfa = nfa
        self.text = text
        self.pos = 0

    def peek(self) -> str | None:
        if self.pos == len(self.text):
            return None
        return self.text[self.pos]

    def take(self) -> str:
        character = self.peek()
        if character is None:
            raise ValueError(f"unexpected end of regular expression {self.text!r}")
        self.pos += 1
        return character

    def parse(self) -> tuple[int, int]:
        fragment = self.alternative()
        if self.peek() is not None:
            raise ValueError(f"unexpected trailing character {self.peek()!r} in regular expression {self.text!r}")
        return fragment

    def alternative(self) -> tuple[int, int]:
        fragments = [self.concatenate()]
        while self.peek() == "|":
            self.take()
            fragments.append(self.concatenate())
        if len(fragments) == 1:
            return fragments[0]

        start = self.nfa.new_state()
        end = self.nfa.new_state()
        for first, last in fragments:
            self.nfa.epsilon[start].append(first)
            self.nfa.epsilon[last].append(end)
        return start, end

    def concatenate(self) -> tuple[int, int]:
        start = end = self.nfa.new_state()
        while self.peek() not in (None, "|", ")"):
            first, last = self.repeat()
            self.nfa.epsilon[end].append(first)
            end = last
        return start, end

    def repeat(self) -> tuple[int, int]:
        first, last = self.atom()
        while self.peek() in ("*", "+", "?"):
            operator = self.take()
            start = self.nfa.new_state()
            end = self.nfa.new_state()
            self.nfa.epsilon[start].append(first)
            self.nfa.epsilon[last].append(end)
            if operator in ("*", "+"):
                self.nfa.epsilon[last].append(first)
            if operator in ("*", "?"):
                self.nfa.epsilon[start].append(end)
            first, last = start, end
        return first, last

    def atom(self) -> tuple[int, int]:
        character = self.take()
        if character == "(":
            fragment = self.alternative()
            if self.take() != ")":
                raise ValueError(f"expected ')' in regular expression {self.text!r}")
            return fragment

        if character == "[":
            characters = self.character_class()
        elif character == "\\":
            characters = {self.escape()}
        elif character in "*+?)]|":
            raise ValueError(f"unexpected character {character!r} in regular expression {self.text!r}")
        else:
            characters = {character}

        start = self.nfa.new_state()
        end = self.nfa.new_state()
        self.nfa.transitions[start].append((frozenset(characters), end))
        return start, end

    def character_class(self) -> set[str]:
        negated = self.peek() == "^"
        if negated:
            self.take()
        characters = set()
        while self.peek() != "]":
            first = self.class_character()
            if self.peek() == "-" and self.text[self.pos + 1:self.pos + 2] not in ("", "]"):
                self.take()
                last = self.class_character()
                characters.update(chr(code) for code in range(ord(first), ord(last) + 1))
            else:
                characters.add(first)
        self.take()
        if negated:
            characters = {chr(code) for code in range(ASCII_SIZE)} - characters
        return characters

    def class_character(self) -> str:
        character = self.take()
        return self.escape() if character == "\\" else character

    def escape(self) -> str:
        character = self.take()
        return ESCAPES.get(character, character)
