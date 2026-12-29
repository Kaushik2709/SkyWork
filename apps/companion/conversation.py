"""Short follow-up commands scoped to one active screen share."""
import re

from spatial import RELATIONS, split_query
from vision import label_words, target_words

PRONOUN = r"(?:it|that(?: button| icon| control| field| menu| option| one)?)"
EXPLAIN = re.compile(
    rf"(?:what (?:does .+ do|is .+ used for|is {PRONOUN}|does .+ mean)|explain .+|"
    r"describe (?:this|the|my) screen|what(?: is|'s) on (?:this|the|my) screen)"
)
NAMED = re.compile(r"(?:what about|how about) (.+)", re.I)
REPEAT = re.compile(r"(?:(?:find|locate|show me|point to|highlight) (?:it|that|that one)(?: again)?|again)")
RECAP = re.compile(r"what did you (?:find|point to)")
RELATIVE = re.compile(
    r"(.+?) (" + "|".join(re.escape(phrase) for phrase, _ in RELATIONS) + r") (?:it|that|that one)"
)
LIMIT = 96


class ContextError(ValueError):
    pass


class Conversation:
    def __init__(self):
        self.last_query = ""

    def clear(self):
        self.last_query = ""

    def confirm(self, query):
        if query:
            self.last_query = query

    @staticmethod
    def command(text):
        return re.sub(r"^(?:and |now |please |(?:could|can|would) you )+", "",
                      text.strip().rstrip("?!. "), flags=re.I)

    def explanation(self, text):
        command = self.command(text)
        normalized = " ".join(command.casefold().split())
        if not EXPLAIN.fullmatch(normalized):
            return None
        # Only bare references require a previous target. Named controls can be explained directly.
        relative = bool(re.fullmatch(
            rf"(?:what does |what is |explain ){PRONOUN}(?: do| used for| mean)?",
            normalized))
        if relative:
            if not self.last_query:
                raise ContextError("Find a visible target first")
            return self.last_query, True
        return command, False

    def resolve(self, text):
        """Return a new search and an optional local reply."""
        command = self.command(text)
        normalized = " ".join(command.casefold().split())
        named = NAMED.fullmatch(command)
        if named:
            command = "Find " + named[1]
            normalized = " ".join(command.casefold().split())
        relative = RELATIVE.fullmatch(normalized)
        repeat, recap = REPEAT.fullmatch(normalized), RECAP.fullmatch(normalized)
        if not (relative or repeat or recap):
            return command if named else text, None
        if not self.last_query:
            raise ContextError("Find a visible target first")
        if recap:
            return None, "Last verified request · " + self.last_query
        if repeat:
            return self.last_query, None
        target, direction, _ = split_query(target_words(self.last_query))
        anchor = " ".join(label_words(target))
        if direction or not anchor:
            raise ContextError("Name the reference target explicitly")
        # Replace only the pronoun. Preserve the original target spelling and punctuation.
        result = re.sub(r"\b(?:it|that|that one)$", anchor, command, flags=re.I)
        if len(result) > LIMIT:
            raise ContextError("Use a shorter target or name the reference explicitly")
        return result, None
