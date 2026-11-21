"""Minimal drawing-object model (line / label / box / chart.point / ...).

Drawings have no effect on strategy simulation, but scripts read their
coordinates back (line.get_y1(), box.get_top(), label.get_x(), ...) and test
them with na(), so the objects must exist and hold their coordinates.
Signatures follow the Pine reference manual (v5/v6); style-only setters are
accepted and ignored.  Getters on an na id return na; setters are no-ops."""
from .series import NA

NEW_PARAMS = {
    "line": ("x1", "y1", "x2", "y2", "xloc", "extend", "color", "style", "width"),
    "label": ("x", "y", "text", "xloc", "yloc", "color", "style", "textcolor", "size", "textalign", "tooltip"),
    "box": ("left", "top", "right", "bottom", "border_color", "border_width", "border_style", "extend",
            "xloc", "bgcolor", "text"),
}
POINT_FORM = {   # first positional args may be chart.point objects
    "line": (("first_point", "second_point"), ("x1", "y1"), ("x2", "y2")),
    "label": (("point",), ("x", "y")),
    "box": (("top_left", "bottom_right"), ("left", "top"), ("right", "bottom")),
}
COORDS = {"line": ("x1", "y1", "x2", "y2"), "label": ("x", "y", "text"), "box": ("left", "top", "right", "bottom")}


class Drawing:
    __slots__ = ("kind", "f", "deleted")

    def __init__(self, kind, f):
        self.kind = kind
        self.f = f
        self.deleted = False

    def __repr__(self):
        return f"{self.kind}({self.f})"


class ChartPoint:
    __slots__ = ("time", "index", "price")

    def __init__(self, time=NA, index=NA, price=NA):
        self.time, self.index, self.price = time, index, price

    def copy(self):
        return ChartPoint(self.time, self.index, self.price)


def _is_na(x):
    return x is None or (isinstance(x, float) and x != x)


def _px(pt, f):
    """x coordinate of a chart.point for a drawing (xloc.bar_time uses the time field)."""
    return pt.time if f.get("xloc") == "xloc.bar_time" else pt.index


def _register(ctx, d):
    """Keep the live drawings of each kind (label.all, line.all, ...); past the
    script's max_<kind>s_count the oldest one is removed (Pine manual)."""
    reg = ctx.__dict__.setdefault("_draw_all", {})
    lst = reg.setdefault(d.kind, [])
    lst.append(d)
    mx = getattr(ctx, "_draw_max", {}).get(d.kind)
    if mx is not None and not _is_na(mx):
        while len(lst) > max(1, min(int(mx), 500)):
            lst.pop(0).deleted = True
    return d


def all_of(ctx, kind):
    lst = ctx.__dict__.get("_draw_all", {}).get(kind, [])
    lst[:] = [d for d in lst if not d.deleted]
    return list(lst)


def _new(ctx, kind, args, kw):
    return _register(ctx, _new0(ctx, kind, args, kw))


def _new0(ctx, kind, args, kw):
    f = {}
    pf = POINT_FORM.get(kind)
    if pf and ((args and isinstance(args[0], ChartPoint)) or any(k in kw for k in pf[0])):
        names = pf[0]
        pts = list(args[:len(names)])
        rest = args[len(names):]
        for n in names[len(pts):]:
            pts.append(kw.pop(n, NA))
        coord = {c for pair in pf[1:] for c in pair}
        f.update(zip([p for p in NEW_PARAMS[kind] if p not in coord], rest))
        f.update(kw)
        for pt, (xn, yn) in zip(pts, pf[1:]):
            if isinstance(pt, ChartPoint):
                f[xn], f[yn] = _px(pt, f), pt.price
        return Drawing(kind, f)
    f.update(zip(NEW_PARAMS.get(kind, ()), args))
    f.update(kw)
    return Drawing(kind, f)


def draw(ctx, name, args, kw):
    kind, _, op = name.rpartition(".")
    if kind == "chart.point":
        if op == "new":
            return ChartPoint(*args, **kw)
        if op == "from_index":
            a = dict(zip(("index", "price"), args), **kw)
            return ChartPoint(NA, a.get("index", NA), a.get("price", NA))
        if op == "from_time":
            a = dict(zip(("time", "price"), args), **kw)
            return ChartPoint(a.get("time", NA), NA, a.get("price", NA))
        if op == "now":
            a = dict(zip(("price",), args), **kw)
            return ChartPoint(ctx.time, ctx.bar_index, a.get("price", ctx.close))
        if op == "copy":
            return args[0].copy() if args and isinstance(args[0], ChartPoint) else NA
        return None
    if op == "new":
        return _new(ctx, kind, list(args), dict(kw))
    kw = dict(kw)
    obj = args[0] if args else kw.pop("id", NA)
    kw.pop("id", None)
    rest = list(args[1:])
    if not isinstance(obj, Drawing):
        return NA if op.startswith("get_") or op == "copy" else None
    if kind == "object":
        kind = obj.kind
    f = obj.f
    if op == "delete":
        obj.deleted = True
        return None
    if op == "copy":
        return _register(ctx, Drawing(obj.kind, dict(f)))
    if op.startswith("get_"):
        key = op[4:]
        if key == "price" and obj.kind == "line":
            x = rest[0] if rest else kw.get("x", NA)
            x1, y1, x2, y2 = (f.get(k, NA) for k in ("x1", "y1", "x2", "y2"))
            if any(_is_na(v) for v in (x, x1, y1, x2, y2)):
                return NA
            return y1 if x2 == x1 else y1 + (x - x1) * (y2 - y1) / (x2 - x1)
        if key in ("first_point", "second_point", "point", "top_left_point", "bottom_right_point"):
            return None
        return f.get(key, NA)
    if op.startswith("set_"):
        key = op[4:]
        vals = rest + list(kw.values())
        if key in ("xy1", "xy2", "xy", "lefttop", "rightbottom"):
            names = {"xy1": ("x1", "y1"), "xy2": ("x2", "y2"), "xy": ("x", "y"),
                     "lefttop": ("left", "top"), "rightbottom": ("right", "bottom")}[key]
            pos = dict(zip(names, rest))
            pos.update({names[0]: kw[k] for k in ("x", "left") if k in kw})
            pos.update({names[1]: kw[k] for k in ("y", "top", "bottom") if k in kw})
            f.update(pos)
        elif key in ("first_point", "second_point", "point", "top_left_point", "bottom_right_point"):
            names = {"first_point": ("x1", "y1"), "second_point": ("x2", "y2"), "point": ("x", "y"),
                     "top_left_point": ("left", "top"), "bottom_right_point": ("right", "bottom")}[key]
            pt = vals[0] if vals else NA
            if isinstance(pt, ChartPoint):
                f[names[0]], f[names[1]] = _px(pt, f), pt.price
        elif vals:
            f[key] = vals[0]
        return None
    return None
