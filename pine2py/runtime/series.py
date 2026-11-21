"""Core value model for the reference runtime.

na   : numeric na is IEEE NaN (fast, propagates through arithmetic like Pine).
       Non-numeric na (string/color/array) is None.  `is_na` accepts both.
Series: history buffer for one variable (or expression) at one call-site
        frame.  History is *per execution*: a value is pushed the first time
        the variable is written during a bar, and later writes on the same
        bar overwrite it.  This matches Pine's model where code in a local
        block that does not run on a bar does not advance its history.
"""
from __future__ import annotations

import math

NA = float("nan")
_isnan = math.isnan


def is_na(x) -> bool:
    return x is None or (x != x)


def nz(x, replacement=0):
    if x is None or x != x:
        return replacement
    return x


def truthy(x) -> bool:
    """Pine condition semantics: na -> false."""
    return x == x and x is not None and bool(x)


class Series:
    __slots__ = ("buf", "last_bar", "maxlen")

    def __init__(self, maxlen: int = 10000):
        self.buf = []
        self.last_bar = -1
        self.maxlen = maxlen

    def set(self, value, bar: int):
        if bar != self.last_bar:
            self.buf.append(value)
            self.last_bar = bar
            if len(self.buf) > 2 * self.maxlen:
                del self.buf[: len(self.buf) - self.maxlen]
        else:
            self.buf[-1] = value
        return value

    def carry(self, bar: int):
        """`var` semantics: start a new bar with the previous bar's value."""
        if bar != self.last_bar:
            self.buf.append(self.buf[-1] if self.buf else NA)
            self.last_bar = bar

    @property
    def empty(self) -> bool:
        return not self.buf

    @property
    def cur(self):
        return self.buf[-1] if self.buf else NA

    def get(self, n=0):
        if n is None or n != n:
            return NA
        n = int(n)
        if n < 0:
            raise IndexError("negative history offset is not allowed in Pine")
        if n >= len(self.buf):
            return NA
        return self.buf[-1 - n]

    # live mode support -------------------------------------------------
    def snapshot(self):
        return (len(self.buf), self.buf[-1] if self.buf else None, self.last_bar)

    def restore(self, snap):
        n, last, lb = snap
        del self.buf[n:]
        if n:
            self.buf[-1] = last
        self.last_bar = lb

    def __repr__(self):
        return f"Series(cur={self.cur!r}, n={len(self.buf)})"


def sub(frame: dict, key):
    """Child state of a frame for a call-site id (created lazily)."""
    d = frame.get(key)
    if d is None:
        d = frame[key] = {}
    return d


def frame_series(frame: dict, key) -> Series:
    s = frame.get(key)
    if s is None:
        s = frame[key] = Series()
    return s


def expr_hist(s: Series, value, offset, bar):
    s.set(value, bar)
    return s.get(offset)


def div(a, b):
    try:
        return a / b
    except ZeroDivisionError:
        return NA
    except TypeError:
        return NA


def mod(a, b):
    try:
        return math.fmod(a, b) if isinstance(a, float) or isinstance(b, float) else (
            a - b * int(a / b))
    except (ZeroDivisionError, ValueError):
        return NA


def prange(start, end, step=None):
    """Pine `for i = start to end [by step]`, end inclusive; direction inferred."""
    if is_na(start) or is_na(end):
        return
    if step is None:
        step = 1 if end >= start else -1
    elif step == 0:
        raise ValueError("for-loop step cannot be 0")
    else:
        step = abs(step) if end >= start else -abs(step)
    i = start
    if step > 0:
        while i <= end:
            yield i
            i += step
    else:
        while i >= end:
            yield i
            i += step


class PineObject:
    """Base class of user-defined types (`type Foo` -> class T_Foo(PineObject))."""
    __slots__ = ()

    def copy(self):
        o = object.__new__(type(self))
        for k in self.__slots__:
            setattr(o, k, getattr(self, k))
        return o

    def __repr__(self):
        return f"{type(self).__name__[2:]}(" + ", ".join(f"{k}={getattr(self, k)!r}" for k in self.__slots__) + ")"


def untuple(v, n):
    """Tuple destructuring: an na result (e.g. request.security() before data is
    available) yields na for every element."""
    if isinstance(v, (tuple, list)):
        return v
    return (NA,) * n


def forin(coll):
    """`for [i, x] in coll` (User Manual, "Loops"): over an array the header re-reads the
    size on every iteration, like `for i = 0 to array.size(id) - 1` (the body may push or
    remove elements); over a map it yields [key, value] pairs (the map must not change size)."""
    if isinstance(coll, dict):
        yield from list(coll.items())
        return
    if coll is None or (isinstance(coll, float) and coll != coll):
        return
    if not isinstance(coll, list):
        yield from enumerate(list(coll))
        return
    i = 0
    while i < len(coll):
        yield i, coll[i]
        i += 1


def ne(a, b):
    """Pine `!=`: like every comparison operator it is false when either operand is na
    (User Manual, Type system > `na` value)."""
    if a is None or b is None or a != a or b != b:
        return False
    return a != b


def land(a, b):
    """Strict `and` (Pine v1-v5): both operands were already evaluated."""
    return a and b


def lor(a, b):
    """Strict `or` (Pine v1-v5)."""
    return a or b
