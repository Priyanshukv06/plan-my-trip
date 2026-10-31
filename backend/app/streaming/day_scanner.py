"""Finds complete day objects inside a JSON document that is still being streamed.

The LLM streams one JSON document in arbitrary fragments, and half a document can't be parsed.
`DayScanner` is fed the fragments and returns the raw text of each element of the top-level
`"days"` array as soon as its closing brace arrives, so it can be shown before the rest exists.

It is a small character-level state machine that reads every character exactly once (O(n) in
total), tracks string/escape state so braces inside text don't count, and only reacts to the
`days` key of the top-level object (a "days" key nested elsewhere is ignored).
"""


class DayScanner:
    def __init__(self, array_key: str = "days") -> None:
        self._array_key = array_key
        self._chunks: list[str] = []
        self._buffer = ""  # text from the start of the current day object (or empty)
        self._stack: list[str] = []  # open containers: "{" or "["
        self._in_string = False
        self._escape = False
        self._string_start_depth = 0
        self._string_chars: list[str] = []
        self._last_string: str | None = None  # last complete string at top-object depth
        self._current_key: str | None = None  # key whose value is being read at depth 1
        self._in_days_array = False
        self._day_open = False

    @property
    def text(self) -> str:
        """Everything fed so far."""
        return "".join(self._chunks)

    def feed(self, fragment: str) -> list[str]:
        self._chunks.append(fragment)
        completed: list[str] = []
        for char in fragment:
            if self._day_open:
                self._buffer += char
            if self._in_string:
                self._consume_string_char(char)
                continue
            if char == '"':
                self._in_string = True
                self._string_start_depth = len(self._stack)
                self._string_chars = []
            elif char in "{[":
                self._open(char)
            elif char in "}]":
                day = self._close(char)
                if day is not None:
                    completed.append(day)
            elif char == ":" and len(self._stack) == 1:
                self._current_key = self._last_string
            elif char == "," and len(self._stack) == 1:
                self._current_key = None
        return completed

    def _consume_string_char(self, char: str) -> None:
        if self._escape:
            self._escape = False
        elif char == "\\":
            self._escape = True
        elif char == '"':
            self._in_string = False
            if self._string_start_depth == 1:
                self._last_string = "".join(self._string_chars)
            return
        if self._string_start_depth == 1:
            self._string_chars.append(char)

    def _open(self, char: str) -> None:
        if (
            char == "["
            and self._stack == ["{"]
            and self._current_key == self._array_key
            and not self._in_days_array
        ):
            self._in_days_array = True
        elif char == "{" and self._in_days_array and len(self._stack) == 2:
            self._day_open = True
            self._buffer = "{"
        self._stack.append(char)

    def _close(self, char: str) -> str | None:
        if not self._stack:
            return None  # malformed input; ignore rather than crash
        self._stack.pop()
        if self._in_days_array and len(self._stack) == 2 and char == "}" and self._day_open:
            self._day_open = False
            day, self._buffer = self._buffer, ""
            return day
        if self._in_days_array and len(self._stack) == 1 and char == "]":
            self._in_days_array = False
        return None
