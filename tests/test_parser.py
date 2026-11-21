import pytest
from pine2py import ast as A
from pine2py.parser import parse
from pine2py.errors import ParseError, UnsupportedError


def one(src):
    return parse(src).body[0]


def test_precedence():
    s = one("x = a + b * c > d and e or f\n")
    e = s.value
    assert isinstance(e, A.BinOp) and e.op == "or"
    assert e.left.op == "and"
    assert e.left.left.op == ">"
    assert e.left.left.left.op == "+"
    assert e.left.left.left.right.op == "*"


def test_ternary_right_assoc_and_history():
    e = one("x = a ? b : c ? d : e[1]\n").value
    assert isinstance(e, A.Ternary) and isinstance(e.other, A.Ternary)
    assert isinstance(e.other.other, A.History)


def test_unary_not_and_neg():
    e = one("x = not a and -b[1] < 0\n").value
    assert e.op == "and" and isinstance(e.left, A.UnaryOp) and e.left.op == "not"
    assert isinstance(e.right.left, A.UnaryOp) and isinstance(e.right.left.operand, A.History)


def test_declarations():
    body = parse("var float x = na\nvarip int y = 0\nseries float z = close\nfloat[] arr = na\n"
                 "array<float> b = array.new<float>(3, 0.0)\nw = 1\n").body
    assert body[0].mode == "var" and body[0].type.name == "float"
    assert body[1].mode == "varip" and body[1].type.name == "int"
    assert body[2].type.qualifier == "series"
    assert body[3].type.is_array
    assert body[4].type.name == "array" and body[4].type.args[0].name == "float"
    assert isinstance(body[4].value, A.Call) and body[4].value.type_args[0].name == "float"
    assert body[5].mode is None and body[5].type is None


def test_reassign_and_compound():
    body = parse("x = 1\nx := 2\nx += 3\n").body
    assert isinstance(body[1], A.Assign) and body[1].op == ":="
    assert body[2].op == "+="


def test_tuple_decl_and_function_tuple_return():
    body = parse("f(a, b = 2) =>\n    s = a + b\n    [s, a - b]\n[p, q] = f(1)\n").body
    f = body[0]
    assert isinstance(f, A.FuncDef) and f.params[1].default.value == 2
    assert isinstance(f.body[-1].expr, A.TupleExpr)
    assert isinstance(body[1], A.TupleDecl) and body[1].names == ["p", "q"]


def test_single_line_function_and_typed_params():
    f = one("f(float x, simple int n = 3) => x * n\n")
    assert f.params[0].type.name == "float" and f.params[1].type.qualifier == "simple"


def test_if_else_if_chain_and_if_expression():
    body = parse("x = if a\n    1\nelse if b\n    2\nelse\n    3\nif c\n    y = 1\n").body
    v = body[0].value
    assert isinstance(v, A.IfExpr)
    assert isinstance(v.orelse[0].expr, A.IfExpr)
    assert isinstance(body[1].expr, A.IfExpr)


def test_for_while_switch():
    body = parse(
        "s = 0.0\nfor i = 0 to 10 by 2\n    s += i\n    if s > 5\n        break\n"
        "for [i, v] in arr\n    s += v\nwhile s > 0\n    s -= 1\n"
        "m = switch x\n    1 => 'a'\n    2 => 'b'\n    => 'c'\n").body
    assert isinstance(body[1].expr, A.ForExpr) and body[1].expr.step.value == 2
    assert isinstance(body[2].expr, A.ForInExpr) and body[2].expr.vars == ["i", "v"]
    assert isinstance(body[3].expr, A.WhileExpr)
    sw = body[4].value
    assert isinstance(sw, A.SwitchExpr) and len(sw.cases) == 3 and sw.cases[2].cond is None


def test_kwargs_and_member_calls():
    e = one("strategy.entry('L', strategy.long, qty = 2, comment = 'x')\n").expr
    assert isinstance(e, A.Call) and [a.name for a in e.args] == [None, None, "qty", "comment"]


def test_wrapped_lines_in_script():
    s = parse("x = close > open and\n     volume > 0\nplot(x ? 1 :\n  0)\n")
    assert len(s.body) == 2


def test_supertrend_file_parses():
    s = parse(open("examples/supertrend_strategy.pine").read())
    assert s.version == 6 and any(isinstance(x, A.FuncDef) for x in s.body)


def test_errors():
    with pytest.raises(ParseError):
        parse("x = (1 + )\n")
    with pytest.raises(ParseError):
        parse("x = 1 2\n")
    imp = parse("import user/lib/1 as l\n").body[0]
    assert (imp.user, imp.name, imp.version, imp.alias) == ("user", "lib", 1, "l")
    from pine2py import transpile
    with pytest.raises(UnsupportedError):      # no source for the library
        transpile("//@version=5\nindicator('t')\nimport user/lib/1 as l\nplot(close)\n", libs=lambda *a: None)
