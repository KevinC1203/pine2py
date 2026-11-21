import pytest
from pine2py.lexer import Lexer, tokenize
from pine2py.errors import LexError


def types(src):
    return [(t.type, t.value) for t in tokenize(src)]


def test_version_annotation_and_comments():
    lx = Lexer("//@version=6\n// plain comment\nx = 1 // trailing\n//@description hello\n")
    toks = lx.tokenize()
    assert lx.version == 6
    assert [a.name for a in lx.annotations] == ["version", "description"]
    assert [(t.type, t.value) for t in toks] == [
        ("NAME", "x"), ("OP", "="), ("INT", 1), ("NEWLINE", None), ("EOF", None)]


def test_indent_dedent():
    src = "if a\n    b = 1\n    if c\n        d = 2\ne = 3\n"
    tt = [t for t, _ in types(src)]
    assert tt.count("INDENT") == 2 and tt.count("DEDENT") == 2
    # dedents come before 'e'
    i = tt.index("DEDENT")
    assert tt[i:i + 3] == ["DEDENT", "DEDENT", "NAME"]


def test_line_continuation_by_indent_not_multiple_of_4():
    src = "x = a +\n  b +\n   c\ny = 2\n"
    vals = [v for t, v in types(src) if t not in ("NEWLINE", "EOF")]
    assert vals == ["x", "=", "a", "+", "b", "+", "c", "y", "=", 2]
    assert [t for t, _ in types(src)].count("NEWLINE") == 2


def test_continuation_inside_parentheses():
    src = "plot(close,\n     title='x',\n    color=color.red)\n"
    tt = [t for t, _ in types(src)]
    assert tt.count("NEWLINE") == 1 and "INDENT" not in tt


def test_literals():
    toks = types("a = 1.5e3 + .5 + 10 + 'it\\'s' + \"q\" + #FF0000 + #ff000080\n")
    vals = [v for t, v in toks if t in ("FLOAT", "INT", "STRING", "COLOR")]
    assert vals == [1500.0, 0.5, 10, "it's", "q", "#FF0000", "#FF000080"]


def test_operators_and_keywords():
    toks = types("x := a >= b and not c or d != e ? f : g => h\n")
    ops = [v for t, v in toks if t in ("OP", "KEYWORD")]
    assert ops == [":=", ">=", "and", "not", "or", "!=", "?", ":", "=>"]


def test_errors():
    with pytest.raises(LexError):
        tokenize("x = 'abc\n")
    with pytest.raises(LexError):
        tokenize("x = (1\n")
    with pytest.raises(LexError):
        tokenize("x = 1 @ 2\n")
