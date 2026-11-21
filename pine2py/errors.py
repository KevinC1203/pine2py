"""Error types for pine2py."""


class PineError(Exception):
    def __init__(self, msg, line=None, col=None):
        self.msg = msg
        self.line = line
        self.col = col
        loc = f" (line {line}, col {col})" if line is not None else ""
        super().__init__(f"{msg}{loc}")


class LexError(PineError):
    pass


class ParseError(PineError):
    pass


class SemanticError(PineError):
    pass


class UnsupportedError(PineError):
    pass
