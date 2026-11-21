"""Reference implementations of Pine built-in functions.

Naming: Pine `a.b` -> Python `a_b`; un-dotted Pine names get an `f_` prefix
(`nz` -> `f_nz`).  Calling conventions (part of the runtime ABI):
  * stateful (ta.*, math.sum, fixnan):  fn(st, ctx, *args, **kwargs)
    `st` is the private dict of the call site.
  * functions in NEEDS_CTX:              fn(ctx, *args, **kwargs)
  * other pure functions:                fn(*args, **kwargs)
Semantics follow the TradingView Pine Script v5/v6 Reference Manual (formulas
given there as Pine pseudo-code are reproduced literally where possible).
"""
from __future__ import annotations

import math
from collections import deque
from datetime import datetime, timedelta, timezone

from .series import NA, is_na, nz as _nz, div

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None


def pyname(pine_name: str) -> str:
    return pine_name.replace(".", "_") if "." in pine_name else "f_" + pine_name


def _isna(x):
    return x is None or x != x


# =====================================================================
# general
# =====================================================================
def f_na(x):
    return x is None or x != x


def f_nz(source, replacement=0):
    return _nz(source, replacement)


def f_int(x):
    if _isna(x):
        return NA
    return int(x)  # truncation toward zero


def f_float(x):
    if x is None:
        return NA
    return float(x)


def f_bool(x):
    return (not _isna(x)) and bool(x)


def f_string(x):
    return x


def f_fixnan(st, ctx, source):
    if _isna(source):
        return st.get("last", NA)
    st["last"] = source
    return source


# =====================================================================
# math
# =====================================================================
def _na_guard(*xs):
    for x in xs:
        if x is None or x != x:
            return True
    return False


def math_abs(x):
    return NA if _isna(x) else abs(x)


def math_ceil(x):
    return NA if _isna(x) else math.ceil(x)


def math_floor(x):
    return NA if _isna(x) else math.floor(x)


def math_round(x, precision=None):
    """Ties round away from zero (Pine: 'rounded to the nearest integer, ties up')."""
    if _isna(x):
        return NA
    if precision is None or _isna(precision):
        return int(math.floor(abs(x) + 0.5)) * (1 if x >= 0 else -1)
    m = 10 ** int(precision)
    return math.floor(abs(x) * m + 0.5) / m * (1 if x >= 0 else -1)


def math_round_to_mintick(ctx, x):
    if _isna(x):
        return NA
    t = ctx.syminfo_mintick
    return math_round(x / t) * t


def math_max(*xs):
    if _na_guard(*xs):
        return NA
    return max(xs)


def math_min(*xs):
    if _na_guard(*xs):
        return NA
    return min(xs)


def math_avg(*xs):
    if _na_guard(*xs):
        return NA
    return sum(xs) / len(xs)


def math_sqrt(x):
    return NA if _isna(x) or x < 0 else math.sqrt(x)


def math_pow(b, e):
    if _na_guard(b, e):
        return NA
    try:
        return math.pow(b, e)
    except (ValueError, OverflowError):
        return NA


def math_log(x):
    return NA if _isna(x) or x <= 0 else math.log(x)


def math_log10(x):
    return NA if _isna(x) or x <= 0 else math.log10(x)


def math_exp(x):
    return NA if _isna(x) else math.exp(x)


def math_sign(x):
    if _isna(x):
        return NA
    return 1.0 if x > 0 else -1.0 if x < 0 else 0.0


def _wrap1(fn):
    return lambda x: NA if _isna(x) else fn(x)


math_sin = _wrap1(math.sin)
math_cos = _wrap1(math.cos)
math_tan = _wrap1(math.tan)
math_asin = _wrap1(math.asin)
math_acos = _wrap1(math.acos)
math_atan = _wrap1(math.atan)
math_todegrees = _wrap1(math.degrees)
math_toradians = _wrap1(math.radians)


def math_sum(st, ctx, source, length):
    length = int(length)
    buf = st.get("b")
    if buf is None:
        buf = st["b"] = deque()
    buf.append(source)
    while len(buf) > length:
        buf.popleft()
    if len(buf) < length or any(_isna(v) for v in buf):
        return NA
    return math.fsum(buf)


# =====================================================================
# ta.*  (stateful; per-call-site state dict `st`)
# =====================================================================
def _window(st, key, value, length):
    buf = st.get(key)
    if buf is None:
        buf = st[key] = deque()
    buf.append(value)
    while len(buf) > length:
        buf.popleft()
    return buf


def ta_sma(st, ctx, source, length):
    """Reference: sum := sum + x[i] / y for i = 0..y-1 (newest first)."""
    length = int(length)
    buf = _window(st, "b", source, length)
    if len(buf) < length:
        return NA
    s = 0.0
    for i in range(length - 1, -1, -1):
        v = buf[i]
        if v != v or v is None:
            return NA
        s = s + v / length
    return s


def _ema_like(st, ctx, source, length, alpha):
    prev = st.get("prev", NA)
    sma_st = st.get("sma")
    if sma_st is None:
        sma_st = st["sma"] = {}
    seed = ta_sma(sma_st, ctx, source, length)
    if prev != prev:
        out = seed
    else:
        out = alpha * source + (1 - alpha) * prev  # prev is never na here
    st["prev"] = out
    return out


def ta_ema(st, ctx, source, length):
    return _ema_like(st, ctx, source, length, 2.0 / (length + 1))


def ta_rma(st, ctx, source, length):
    return _ema_like(st, ctx, source, length, 1.0 / length)


def ta_wma(st, ctx, source, length):
    length = int(length)
    buf = _window(st, "b", source, length)
    if len(buf) < length or any(_isna(v) for v in buf):
        return NA
    norm = 0.0
    s = 0.0
    for i in range(length):
        w = (length - i) * length
        norm += w
        s += buf[-1 - i] * w
    return s / norm


def ta_vwma(st, ctx, source, length):
    a = ta_sma(st.setdefault("a", {}), ctx, source * ctx.volume, length)
    b = ta_sma(st.setdefault("b", {}), ctx, ctx.volume, length)
    return NA if _na_guard(a, b) or b == 0 else a / b


def _true_range(ctx, handle_na):
    pc = ctx.prev_close
    if pc != pc:
        return ctx.high - ctx.low if handle_na else NA
    return max(ctx.high - ctx.low, abs(ctx.high - pc), abs(ctx.low - pc))


def ta_tr(st, ctx, handle_na=False):
    return _true_range(ctx, handle_na)


def ta_atr(st, ctx, length):
    return ta_rma(st, ctx, _true_range(ctx, True), length)


def ta_rsi(st, ctx, source, length):
    prev = st.get("p", NA)
    st["p"] = source
    u = math_max(source - prev, 0) if not _na_guard(source, prev) else NA
    d = math_max(prev - source, 0) if not _na_guard(source, prev) else NA
    ru = ta_rma(st.setdefault("u", {}), ctx, u, length)
    rd = ta_rma(st.setdefault("d", {}), ctx, d, length)
    if _na_guard(ru, rd):
        return NA
    if rd == 0:
        return 100.0 if ru != 0 else 50.0
    rs = ru / rd
    return 100 - 100 / (1 + rs)


def _hl_args(ctx, args, default_attr):
    if len(args) == 1:
        return getattr(ctx, default_attr), args[0]
    return args[0], args[1]


def ta_highest(st, ctx, *args, source=None, length=None):
    if source is None and length is None:
        source, length = _hl_args(ctx, args, "high")
    elif source is None:
        source = ctx.high if not args else args[0]
    length = int(length)
    buf = _window(st, "b", source, length)
    if len(buf) < length:
        return NA
    vals = [v for v in buf if not _isna(v)]
    return max(vals) if vals else NA


def ta_lowest(st, ctx, *args, source=None, length=None):
    if source is None and length is None:
        source, length = _hl_args(ctx, args, "low")
    elif source is None:
        source = ctx.low if not args else args[0]
    length = int(length)
    buf = _window(st, "b", source, length)
    if len(buf) < length:
        return NA
    vals = [v for v in buf if not _isna(v)]
    return min(vals) if vals else NA


def ta_highestbars(st, ctx, *args):
    source, length = _hl_args(ctx, args, "high")
    length = int(length)
    buf = _window(st, "b", source, length)
    if len(buf) < length:
        return NA
    best, off = None, 0
    for i in range(len(buf)):
        v = buf[-1 - i]
        if not _isna(v) and (best is None or v > best):
            best, off = v, i
    return -off if best is not None else NA


def ta_lowestbars(st, ctx, *args):
    source, length = _hl_args(ctx, args, "low")
    length = int(length)
    buf = _window(st, "b", source, length)
    if len(buf) < length:
        return NA
    best, off = None, 0
    for i in range(len(buf)):
        v = buf[-1 - i]
        if not _isna(v) and (best is None or v < best):
            best, off = v, i
    return -off if best is not None else NA


def ta_crossover(st, ctx, source1, source2):
    source1 = NA if source1 is None else source1
    source2 = NA if source2 is None else source2
    pa, pb = st.get("a", NA), st.get("b", NA)
    st["a"], st["b"] = source1, source2
    return bool(source1 > source2 and pa <= pb)


def ta_crossunder(st, ctx, source1, source2):
    source1 = NA if source1 is None else source1
    source2 = NA if source2 is None else source2
    pa, pb = st.get("a", NA), st.get("b", NA)
    st["a"], st["b"] = source1, source2
    return bool(source1 < source2 and pa >= pb)


def ta_cross(st, ctx, source1, source2):
    source1 = NA if source1 is None else source1
    source2 = NA if source2 is None else source2
    pa, pb = st.get("a", NA), st.get("b", NA)
    st["a"], st["b"] = source1, source2
    return bool((source1 > source2 and pa <= pb) or (source1 < source2 and pa >= pb))


def ta_change(st, ctx, source, length=1):
    length = int(length)
    buf = _window(st, "b", source, length + 1)
    if len(buf) <= length:
        return NA if not isinstance(source, bool) else False
    old = buf[0]
    if isinstance(source, bool):
        return source != old
    if _na_guard(source, old):
        return NA
    return source - old


def ta_mom(st, ctx, source, length):
    return ta_change(st, ctx, source, length)


def ta_roc(st, ctx, source, length):
    length = int(length)
    buf = _window(st, "b", source, length + 1)
    if len(buf) <= length or _na_guard(source, buf[0]) or buf[0] == 0:
        return NA
    return 100 * (source - buf[0]) / buf[0]


def _sma_window(st, source, length):
    length = int(length)
    buf = _window(st, "b", source, length)
    if len(buf) < length or any(_isna(v) for v in buf):
        return None
    return buf


def ta_variance(st, ctx, source, length, biased=True):
    buf = _sma_window(st, source, length)
    if buf is None:
        return NA
    n = len(buf)
    mean = sum(buf) / n
    ss = sum((v - mean) ** 2 for v in buf)
    return ss / n if biased else (ss / (n - 1) if n > 1 else NA)


def ta_stdev(st, ctx, source, length, biased=True):
    v = ta_variance(st, ctx, source, length, biased)
    return NA if _isna(v) else math.sqrt(v)


def ta_dev(st, ctx, source, length):
    buf = _sma_window(st, source, length)
    if buf is None:
        return NA
    mean = sum(buf) / len(buf)
    return sum(abs(v - mean) for v in buf) / len(buf)


def ta_bb(st, ctx, series, length, mult):
    basis = ta_sma(st.setdefault("m", {}), ctx, series, length)
    dev = ta_stdev(st.setdefault("s", {}), ctx, series, length)
    if _na_guard(basis, dev):
        return (basis, NA, NA)
    return (basis, basis + mult * dev, basis - mult * dev)


def ta_macd(st, ctx, source, fastlen, slowlen, siglen):
    f = ta_ema(st.setdefault("f", {}), ctx, source, fastlen)
    s = ta_ema(st.setdefault("s", {}), ctx, source, slowlen)
    m = f - s
    sig = ta_ema(st.setdefault("g", {}), ctx, m, siglen)
    return (m, sig, m - sig)


def ta_cum(st, ctx, source):
    st["s"] = st.get("s", 0.0) + _nz(source)
    return st["s"]


def ta_barssince(st, ctx, condition):
    if condition is True or (not _isna(condition) and condition):
        st["n"] = 0
    elif "n" in st:
        st["n"] += 1
    return st.get("n", NA)


def ta_valuewhen(st, ctx, condition, source, occurrence=0):
    hist = st.get("h")
    if hist is None:
        hist = st["h"] = deque(maxlen=max(int(occurrence) + 1, 1) + 64)
    if condition is True or (not _isna(condition) and condition):
        hist.append(source)
    occ = int(occurrence)
    return hist[-1 - occ] if occ < len(hist) else NA


def ta_rising(st, ctx, source, length):
    length = int(length)
    buf = _window(st, "b", source, length + 1)
    if len(buf) <= length:
        return False
    cur = buf[-1]
    return all(not _isna(v) and cur > v for v in list(buf)[:-1])


def ta_falling(st, ctx, source, length):
    length = int(length)
    buf = _window(st, "b", source, length + 1)
    if len(buf) <= length:
        return False
    cur = buf[-1]
    return all(not _isna(v) and cur < v for v in list(buf)[:-1])


def _pivot(st, ctx, args, default_attr, is_high):
    if len(args) == 2:
        source, left, right = getattr(ctx, default_attr), args[0], args[1]
    else:
        source, left, right = args
    left, right = int(left), int(right)
    buf = _window(st, "b", source, left + right + 1)
    if len(buf) < left + right + 1:
        return NA
    c = buf[left]
    if _isna(c):
        return NA
    others_l = [buf[i] for i in range(left)]
    others_r = [buf[i] for i in range(left + 1, left + right + 1)]
    if is_high:
        ok = all(_isna(v) or c > v for v in others_l) and all(_isna(v) or c >= v for v in others_r)
    else:
        ok = all(_isna(v) or c < v for v in others_l) and all(_isna(v) or c <= v for v in others_r)
    return c if ok else NA


def ta_pivothigh(st, ctx, *args):
    return _pivot(st, ctx, args, "high", True)


def ta_pivotlow(st, ctx, *args):
    return _pivot(st, ctx, args, "low", False)


def ta_supertrend(st, ctx, factor, atrPeriod):
    """Reproduces the Pine pseudo-code published for ta.supertrend()."""
    src = ctx.hl2
    atr = ta_atr(st.setdefault("atr", {}), ctx, atrPeriod)
    upper = src + factor * atr
    lower = src - factor * atr
    prev_lower = _nz(st.get("lower", NA))
    prev_upper = _nz(st.get("upper", NA))
    pc = ctx.prev_close
    lower = lower if (lower > prev_lower or pc < prev_lower) else prev_lower
    upper = upper if (upper < prev_upper or pc > prev_upper) else prev_upper
    prev_atr = st.get("atrp", NA)
    prev_st = st.get("st", NA)
    if _isna(prev_atr):
        direction = 1
    elif prev_st == prev_upper:
        direction = -1 if ctx.close > upper else 1
    else:
        direction = 1 if ctx.close < lower else -1
    supertrend = lower if direction == -1 else upper
    st["lower"], st["upper"], st["atrp"], st["st"] = lower, upper, atr, supertrend
    return (supertrend, direction)


# =====================================================================
# time
# =====================================================================
_TZ_CACHE = {}


def _tz(name):
    if name in _TZ_CACHE:
        return _TZ_CACHE[name]
    if name in (None, "", "UTC", "Etc/UTC", "GMT"):
        tz = timezone.utc
    elif name.startswith(("UTC", "GMT")) and len(name) > 3:
        sign = 1 if name[3] == "+" else -1
        hh, _, mm = name[4:].partition(":")
        tz = timezone(sign * timedelta(hours=int(hh), minutes=int(mm or 0)))
    else:
        tz = ZoneInfo(name)
    _TZ_CACHE[name] = tz
    return tz


_MONTHS = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep",
                                            "oct", "nov", "dec"))}


def parse_date_string(s, tzname=None):
    """Date strings accepted by timestamp(): IETF RFC 2822 style ("1 Jan 2024 00:00",
    "Feb 01 2020 22:10:05 GMT+3") or ISO 8601 ("2011-10-10T14:48:00+0300")."""
    import re as _re
    txt = s.strip()
    try:
        dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_tz(tzname))
        return int(dt.timestamp() * 1000)
    except ValueError:
        pass
    tz = None
    m = _re.search(r"(?:GMT|UTC)\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?\s*$", txt)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        tz = timezone(sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3) or 0)))
        txt = txt[:m.start()]
    else:
        m = _re.search(r"\s([+-])(\d{2}):?(\d{2})\s*$", txt)
        if m:
            sign = 1 if m.group(1) == "+" else -1
            tz = timezone(sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3))))
            txt = txt[:m.start()]
        elif _re.search(r"\b(GMT|UTC|Z)\s*$", txt):
            tz = timezone.utc
            txt = _re.sub(r"\b(GMT|UTC|Z)\s*$", "", txt)
    year = month = day = None
    hh = mi = ss = 0
    for tok in _re.findall(r"\d{1,2}:\d{2}(?::\d{2})?|[A-Za-z]+|\d+", txt):
        if ":" in tok:
            parts = [int(x) for x in tok.split(":")]
            hh, mi = parts[0], parts[1]
            ss = parts[2] if len(parts) > 2 else 0
        elif tok.isalpha():
            if tok[:3].lower() in _MONTHS:
                month = _MONTHS[tok[:3].lower()]
        elif len(tok) == 4:
            year = int(tok)
        elif day is None:
            day = int(tok)
        elif month is None:
            month = int(tok)
    if None in (year, month, day):
        raise ValueError(f"timestamp(): cannot parse {s!r}")
    dt = datetime(year, month, day, hh, mi, ss, tzinfo=tz or _tz(tzname))
    return int(dt.timestamp() * 1000)


def f_timestamp(ctx, *args):
    tzname = ctx.syminfo_timezone
    if args and isinstance(args[0], str):
        if len(args) == 1:  # date string
            return parse_date_string(args[0], tzname)
        if len(args) == 2 and isinstance(args[1], str):   # timestamp(timezone, dateString)
            return parse_date_string(args[1], args[0])
        tzname, args = args[0], args[1:]
    if _na_guard(*args):
        return NA
    year, month, day = int(args[0]), int(args[1]), int(args[2])
    if not 1 <= year + (month - 1) // 12 <= 9999:
        # outside Python's datetime range (e.g. "stop year" inputs like 77777777): plain
        # proleptic-Gregorian arithmetic, using the timezone offset of the nearest valid year
        return _timestamp_far(tzname, year, month, day, *[int(a) for a in args[3:6]])
    hour = int(args[3]) if len(args) > 3 else 0
    minute = int(args[4]) if len(args) > 4 else 0
    second = int(args[5]) if len(args) > 5 else 0
    # Pine accepts out-of-range components (e.g. day 31 in Feb) -> roll over
    y = year + (month - 1) // 12
    m = (month - 1) % 12 + 1
    base = datetime(y, m, 1, tzinfo=_tz(tzname))
    try:
        dt = base + timedelta(days=day - 1, hours=hour, minutes=minute, seconds=second)
    except OverflowError:
        return NA
    return int(dt.timestamp() * 1000)


def _days_from_civil(y, m, d):
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def _timestamp_far(tzname, year, month, day, hour=0, minute=0, second=0):
    y = year + (month - 1) // 12
    m = (month - 1) % 12 + 1
    ref = datetime(min(max(y, 1), 9999), m, 1, tzinfo=_tz(tzname))
    off = ref.utcoffset().total_seconds() if ref.utcoffset() else 0
    secs = (_days_from_civil(y, m, 1) + day - 1) * 86400 + hour * 3600 + minute * 60 + second - off
    return int(secs * 1000)


def _dt(ctx, t, tz=None):
    return datetime.fromtimestamp(t / 1000.0, _tz(tz or ctx.syminfo_timezone))


def f_year(ctx, time, timezone=None):
    return NA if _isna(time) else _dt(ctx, time, timezone).year


def f_month(ctx, time, timezone=None):
    return NA if _isna(time) else _dt(ctx, time, timezone).month


def f_dayofmonth(ctx, time, timezone=None):
    return NA if _isna(time) else _dt(ctx, time, timezone).day


def f_dayofweek(ctx, time, timezone=None):
    return NA if _isna(time) else (_dt(ctx, time, timezone).isoweekday() % 7) + 1


def f_hour(ctx, time, timezone=None):
    return NA if _isna(time) else _dt(ctx, time, timezone).hour


def f_minute(ctx, time, timezone=None):
    return NA if _isna(time) else _dt(ctx, time, timezone).minute


def f_second(ctx, time, timezone=None):
    return NA if _isna(time) else _dt(ctx, time, timezone).second


def in_session(ctx, t, session, timezone=None):
    """True when the bar opening at `t` lies inside `session` ("HHMM-HHMM[,HHMM-HHMM][:days]",
    days 1=Sunday..7=Saturday), evaluated in the exchange (or given) time zone."""
    if session in (None, "", "24x7"):
        return True
    sess = str(session)
    import re as _re
    if not _re.match(r"^\s*\d{4}-\d{4}(\s*,\s*\d{4}-\d{4})*\s*(:\d+)?\s*$", sess):
        # Not a session string (e.g. a time zone passed positionally: time(tf, "America/New_York")).
        # Black-box: TV still produces trades for such scripts, i.e. the argument does not
        # restrict the bars.
        return True
    days = None
    if ":" in sess:
        sess, ds = sess.split(":", 1)
        days = {int(c) for c in ds if c.isdigit()}
    d = _dt(ctx, t, timezone)
    m = d.hour * 60 + d.minute
    pine_dow = d.isoweekday() % 7 + 1          # Sunday=1
    for part in sess.split(","):
        part = part.strip()
        if not part or "-" not in part:
            continue
        a, b = part.split("-")
        sa = int(a[:2]) * 60 + int(a[2:4])
        sb = int(b[:2]) * 60 + int(b[2:4])
        if sa == sb:
            ok, day = True, pine_dow
        elif sa < sb:
            ok, day = sa <= m < sb, pine_dow
        else:                                   # overnight session: belongs to the day it ends
            ok = m >= sa or m < sb
            day = pine_dow % 7 + 1 if m >= sa else pine_dow
        if ok and (days is None or day in days):
            return True
    return False


def _tf_period_start(ctx, timeframe):
    if timeframe in (None, "", ctx.timeframe_period):
        return ctx.time
    tf = str(timeframe).upper()
    unit = tf[-1] if tf[-1] in "SDWM" else ""
    n = int(tf[:-1] or 1) if unit else int(tf)
    t = ctx.time
    if unit in ("", "S"):
        span = n * (60000 if unit == "" else 1000)
        return t - t % span
    d = _dt(ctx, t)
    if unit == "D":
        key = (d.date().toordinal() - 1) // n
    elif unit == "W":
        key = (d.date().toordinal() - d.isoweekday() + 1) // (7 * n)
    else:
        key = (d.year * 12 + d.month - 1) // n
    cache = ctx.__dict__.setdefault("_tf_start_cache", {})
    prev = cache.get(tf)
    if prev is None or prev[0] != key:
        cache[tf] = (key, t)
        return t
    return prev[1]


def f_time(ctx, timeframe=None, session=None, timezone=None, bars_back=None):
    t = _tf_period_start(ctx, timeframe)
    if session not in (None, "") and not in_session(ctx, ctx.time, session, timezone):
        return NA
    return t


# =====================================================================
# strings / colors
# =====================================================================
_MINTICK = [0.01]          # set by the Context: format.mintick needs the chart's tick size


def decimal_format(value, pattern):
    """Number formatting with Pine/Java DecimalFormat patterns: '#' optional digit,
    '0' required digit, ',' grouping, '.' decimal point, '%' suffix (x100), literal
    prefix/suffix, ';' negative sub-pattern (first part is used)."""
    from decimal import Decimal, ROUND_HALF_UP
    pat = pattern.split(";")[0]
    num_chars = set("#0,.")
    i0 = next((i for i, ch in enumerate(pat) if ch in num_chars), len(pat))
    i1 = len(pat) - next((i for i, ch in enumerate(reversed(pat)) if ch in num_chars), len(pat))
    prefix, body, suffix = pat[:i0], pat[i0:i1], pat[i1:]
    prefix, suffix = prefix.replace("'", ""), suffix.replace("'", "")
    v = float(value)
    if "%" in prefix + suffix:
        v *= 100
    elif "\u2030" in prefix + suffix:
        v *= 1000
    ip, _, fp = body.partition(".")
    min_int = ip.count("0")
    group = len(ip) - ip.rfind(",") - 1 if "," in ip else 0
    min_frac, max_frac = fp.count("0"), len(fp.replace(",", ""))
    q = Decimal(repr(abs(v))).quantize(Decimal(1).scaleb(-max_frac), rounding=ROUND_HALF_UP)
    txt = f"{q:f}"
    a, _, b = txt.partition(".")
    b = b.rstrip("0")
    if len(b) < min_frac:
        b = b + "0" * (min_frac - len(b))
    a = a.lstrip("0")
    if len(a) < min_int:
        a = "0" * (min_int - len(a)) + a
    if group:
        rev = a[::-1]
        a = ",".join(rev[i:i + group] for i in range(0, len(rev), group))[::-1]
    out = a + ("." + b if b else "")
    if not out:
        out = "0"
    neg = v < 0 and any(ch not in "0.," for ch in out)
    return ("-" if neg else "") + prefix + out + suffix


def str_tostring(value, format=None):
    if _isna(value):
        return "NaN"
    if format is not None and isinstance(value, (int, float)) and not isinstance(value, bool):
        if format in ("format.mintick", "mintick"):
            mt = _MINTICK[0] or 0.01
            dec = max(0, -int(math.floor(math.log10(mt) + 1e-9))) if mt < 1 else 0
            return decimal_format(round(value / mt) * mt, "0" + ("." + "0" * dec if dec else ""))
        if format in ("format.percent", "percent"):
            return decimal_format(value, "0.00") + "%"
        if format in ("format.volume", "volume"):
            return decimal_format(value, "0.###")
        if format in ("format.inherit", "inherit", "format.price", "price"):
            format = None
        elif any(ch in format for ch in "#0"):
            return decimal_format(value, format)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value)) if abs(value) < 1e16 else repr(value)
    return str(value)


def str_format(fmt, *args):
    """str.format(): {i}, {i,number}, {i,number,integer|percent|currency|<pattern>}."""
    import re as _re

    def rep(m):
        i = int(m.group(1))
        if i >= len(args):
            return m.group(0)
        a = args[i]
        kind, style = (m.group(2) or "").strip(), (m.group(3) or "").strip()
        if kind == "number" and isinstance(a, (int, float)) and not _isna(a):
            if style == "integer":
                return decimal_format(a, "#,##0")
            if style == "percent":
                return decimal_format(a, "#,##0%")
            if style == "currency":
                return "$" + decimal_format(a, "#,##0.00")
            return decimal_format(a, style or "#,##0.###")
        return str_tostring(a)
    return _re.sub(r"\{(\d+)(?:\s*,\s*(\w+)(?:\s*,\s*([^}]*))?)?\}", rep, fmt)


def str_length(s):
    return NA if s is None else len(s)


def str_contains(s, sub):
    return s is not None and sub in s


def str_startswith(s, sub):
    return s is not None and s.startswith(sub)


def str_endswith(s, sub):
    return s is not None and s.endswith(sub)


def str_upper(s):
    return None if s is None else s.upper()


def str_lower(s):
    return None if s is None else s.lower()


def str_replace_all(s, target, replacement):
    return None if s is None else s.replace(target, replacement)


def str_tonumber(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return NA


def color_new(color, transp=0):
    if color is None or (transp is not None and transp != transp):
        return None
    base = color[:7] if isinstance(color, str) and color.startswith("#") else color
    a = int(round(255 * (1 - (transp or 0) / 100)))
    return f"{base}{a:02X}" if isinstance(base, str) and base.startswith("#") else color


def color_rgb(r, g, b, transp=0):
    if any(x is None or x != x for x in (r, g, b)) or (transp is not None and transp != transp):
        return None
    a = int(round(255 * (1 - (transp or 0) / 100)))
    return f"#{int(r):02X}{int(g):02X}{int(b):02X}{a:02X}"


def _ch(c, i):
    return int(c[1 + 2 * i:3 + 2 * i], 16) if c and len(c) >= 7 else NA


def color_r(c):
    return _ch(c, 0)


def color_g(c):
    return _ch(c, 1)


def color_b(c):
    return _ch(c, 2)


def color_t(c):
    if not c or len(c) < 9:
        return 0
    return round(100 * (1 - int(c[7:9], 16) / 255))


def color_from_gradient(value, bottom_value, top_value, bottom_color, top_color):
    return top_color if not _isna(value) and value >= (bottom_value + top_value) / 2 else bottom_color


# =====================================================================
# arrays (Python lists)
# =====================================================================
def array_new(size=0, initial_value=NA):
    return [initial_value] * (0 if _isna(size) else int(size))


array_new_float = array_new
array_new_int = array_new


def array_new_bool(size=0, initial_value=False):
    return [initial_value] * int(size)


def array_new_string(size=0, initial_value=None):
    return [initial_value] * (0 if _isna(size) else int(size))


def array_from(*xs):
    return list(xs)


def array_push(a, v):
    a.append(v)


def array_pop(a):
    return a.pop()


def array_get(a, i):
    return a[int(i)]


def array_set(a, i, v):
    a[int(i)] = v


def array_size(a):
    return len(a)


def array_clear(a):
    a.clear()


def array_sum(a):
    return NA if any(_isna(v) for v in a) else math.fsum(a)


def array_avg(a):
    return NA if not a else array_sum(a) / len(a)


def array_max(a, nth=0):
    vals = sorted((v for v in a if not _isna(v)), reverse=True)
    return vals[int(nth)] if len(vals) > nth else NA


def array_min(a, nth=0):
    vals = sorted(v for v in a if not _isna(v))
    return vals[int(nth)] if len(vals) > nth else NA


def array_shift(a):
    return a.pop(0)


def array_unshift(a, v):
    a.insert(0, v)


def array_insert(a, i, v):
    a.insert(int(i), v)


def array_remove(a, i):
    return a.pop(int(i))


def array_includes(a, v):
    return v in a


def array_indexof(a, v):
    try:
        return a.index(v)
    except ValueError:
        return -1


def array_slice(a, i, j):
    return a[int(i):int(j)]


def array_copy(a):
    return list(a)


def array_first(a):
    return a[0]


def array_last(a):
    return a[-1]


def array_sort(a, order="order.ascending"):
    a.sort(reverse=(order == "order.descending"))


def array_reverse(a):
    a.reverse()


def array_stdev(a, biased=True):
    n = len(a)
    if n == 0:
        return NA
    m = sum(a) / n
    ss = sum((v - m) ** 2 for v in a)
    return math.sqrt(ss / n if biased else ss / (n - 1))


# =====================================================================
# strategy trade introspection (delegates to the broker)
# =====================================================================
def strategy_closedtrades_profit(ctx, i):
    return ctx.broker.closed[int(i)].net_pnl


def strategy_closedtrades_entry_price(ctx, i):
    return ctx.broker.closed[int(i)].entry_price


def strategy_closedtrades_exit_price(ctx, i):
    return ctx.broker.closed[int(i)].exit_price


def strategy_closedtrades_entry_bar_index(ctx, i):
    return ctx.broker.closed[int(i)].entry_bar


def strategy_closedtrades_exit_bar_index(ctx, i):
    return ctx.broker.closed[int(i)].exit_bar


def strategy_closedtrades_size(ctx, i):
    t = ctx.broker.closed[int(i)]
    return t.qty * t.direction


def strategy_opentrades_entry_price(ctx, i):
    return ctx.broker.open[int(i)].entry_price


def strategy_opentrades_size(ctx, i):
    t = ctx.broker.open[int(i)]
    return t.qty * t.direction


def strategy_opentrades_profit(ctx, i):
    t = ctx.broker.open[int(i)]
    return t.direction * (ctx.close - t.entry_price) * t.qty - t.entry_comm


def strategy_opentrades_entry_bar_index(ctx, i):
    return ctx.broker.open[int(i)].entry_bar



# =====================================================================
# v0.2 additions
# =====================================================================
def f___sadd(a, b):
    """String `+`: na operands concatenate as empty strings."""
    if not isinstance(a, str):
        a = "" if _isna(a) else str_tostring(a)
    if not isinstance(b, str):
        b = "" if _isna(b) else str_tostring(b)
    return a + b


def f___copy(obj):
    return obj.copy() if hasattr(obj, "copy") else obj


def ta_stoch(st, ctx, source, high, low, length):
    hh = ta_highest(st.setdefault("h", {}), ctx, high, length)
    ll = ta_lowest(st.setdefault("l", {}), ctx, low, length)
    if _na_guard(source, hh, ll) or hh == ll:
        return NA
    return 100 * (source - ll) / (hh - ll)


def ta_cci(st, ctx, source, length):
    buf = _sma_window(st, source, length)
    if buf is None:
        return NA
    mean = sum(buf) / len(buf)
    dev = sum(abs(v - mean) for v in buf) / len(buf)
    return NA if dev == 0 else (source - mean) / (0.015 * dev)


def ta_mfi(st, ctx, series, length):
    prev = st.get("p", NA)
    st["p"] = series
    ch = series - prev if not _na_guard(series, prev) else NA
    up = NA if _isna(ch) else (0.0 if ch <= 0 else series) * ctx.volume
    dn = NA if _isna(ch) else (0.0 if ch >= 0 else series) * ctx.volume
    u = math_sum(st.setdefault("u", {}), ctx, up, length)
    d = math_sum(st.setdefault("d", {}), ctx, dn, length)
    if _na_guard(u, d):
        return NA
    if d == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + u / d)


def ta_sar(st, ctx, start, inc, maximum):
    """Wilder's parabolic SAR (follows the Pine pseudo-code in the reference)."""
    h, l = ctx.high, ctx.low
    bi = st.get("n", 0)
    st["n"] = bi + 1
    if bi == 0:
        st.update(ph=h, pl=l, pc=ctx.close)
        return NA
    if bi == 1:
        if ctx.close > st["pc"]:
            st.update(up=True, ep=h, sar=st["pl"])
        else:
            st.update(up=False, ep=l, sar=st["ph"])
        st["af"] = start
        first = True
    else:
        first = False
    up, sar, ep, af = st["up"], st["sar"], st["ep"], st["af"]
    if not first:
        sar = sar + af * (ep - sar)
    if up:
        if l <= sar and not first:
            up, sar, ep, af = False, max(ep, h), l, start
        else:
            if h > ep:
                ep = h
                af = min(af + inc, maximum)
    else:
        if h >= sar and not first:
            up, sar, ep, af = True, min(ep, l), h, start
        else:
            if l < ep:
                ep = l
                af = min(af + inc, maximum)
    if up:
        sar = min(sar, st["pl"], st.get("ppl", st["pl"]))
    else:
        sar = max(sar, st["ph"], st.get("pph", st["ph"]))
    st.update(up=up, sar=sar, ep=ep, af=af, ppl=st["pl"], pph=st["ph"], pl=l, ph=h)
    return sar


def ta_linreg(st, ctx, source, length, offset=0):
    length = int(length)
    buf = _window(st, "b", source, length)
    if len(buf) < length or any(_isna(v) for v in buf):
        return NA
    n = length
    sx = sy = sxx = sxy = 0.0
    for i in range(n):
        x = i + 1.0          # oldest -> newest
        y = buf[i]
        sx += x; sy += y; sxx += x * x; sxy += x * y
    den = n * sxx - sx * sx
    slope = (n * sxy - sx * sy) / den if den else 0.0
    intercept = (sy - slope * sx) / n
    return intercept + slope * (n - offset)


def ta_hma(st, ctx, source, length):
    length = int(length)
    a = ta_wma(st.setdefault("a", {}), ctx, source, max(int(length / 2), 1))
    b = ta_wma(st.setdefault("b", {}), ctx, source, length)
    raw = 2 * a - b if not _na_guard(a, b) else NA
    return ta_wma(st.setdefault("c", {}), ctx, raw, max(int(math.floor(math.sqrt(length))), 1))


def ta_alma(st, ctx, series, length, offset, sigma, floor=False):
    length = int(length)
    buf = _window(st, "b", series, length)
    if len(buf) < length or any(_isna(v) for v in buf):
        return NA
    m = math.floor(offset * (length - 1)) if floor else offset * (length - 1)
    s = length / sigma
    norm = total = 0.0
    for i in range(length):
        w = math.exp(-((i - m) ** 2) / (2 * s * s))
        norm += w
        total += buf[i] * w      # buf[0] is the oldest = series[length-1-i]
    return total / norm


def ta_swma(st, ctx, source):
    buf = _window(st, "b", source, 4)
    if len(buf) < 4 or any(_isna(v) for v in buf):
        return NA
    return buf[0] / 6 + buf[1] * 2 / 6 + buf[2] * 2 / 6 + buf[3] / 6


def ta_dmi(st, ctx, diLength, adxSmoothing):
    ph, pl = st.get("ph", NA), st.get("pl", NA)
    st["ph"], st["pl"] = ctx.high, ctx.low
    up = ctx.high - ph if not _isna(ph) else NA
    down = pl - ctx.low if not _isna(pl) else NA
    plusDM = NA if _isna(up) else (up if (up > down and up > 0) else 0.0)
    minusDM = NA if _isna(down) else (down if (down > up and down > 0) else 0.0)
    trur = ta_rma(st.setdefault("tr", {}), ctx, _true_range(ctx, False), diLength)
    p = ta_rma(st.setdefault("p", {}), ctx, plusDM, diLength)
    m = ta_rma(st.setdefault("m", {}), ctx, minusDM, diLength)
    plus = f_fixnan(st.setdefault("fp", {}), ctx, NA if _na_guard(p, trur) or trur == 0 else 100 * p / trur)
    minus = f_fixnan(st.setdefault("fm", {}), ctx, NA if _na_guard(m, trur) or trur == 0 else 100 * m / trur)
    if _na_guard(plus, minus):
        adx_in = NA
    else:
        ssum = plus + minus
        adx_in = abs(plus - minus) / (1 if ssum == 0 else ssum)
    adx = ta_rma(st.setdefault("a", {}), ctx, adx_in, adxSmoothing)
    return (plus, minus, NA if _isna(adx) else 100 * adx)


def _new_day(ctx, st):
    d = f_dayofmonth(ctx, ctx.time), f_month(ctx, ctx.time), f_year(ctx, ctx.time)
    nd = st.get("day") != d
    st["day"] = d
    return nd


def ta_vwap(st, ctx, source=None, anchor=None, stdev_mult=None):
    src = ctx.hlc3 if source is None else source
    reset = _new_day(ctx, st) if anchor is None else (anchor is True or (not _isna(anchor) and bool(anchor)))
    if reset or "pv" not in st:
        st["pv"] = st["v"] = st["pv2"] = 0.0
    v = ctx.volume
    st["pv"] += src * v
    st["v"] += v
    st["pv2"] += src * src * v
    if st["v"] == 0:
        return NA if stdev_mult is None else (NA, NA, NA)
    vw = st["pv"] / st["v"]
    if stdev_mult is None:
        return vw
    var = max(st["pv2"] / st["v"] - vw * vw, 0.0)
    sd = math.sqrt(var)
    return (vw, vw + stdev_mult * sd, vw - stdev_mult * sd)


def ta_percentrank(st, ctx, source, length):
    length = int(length)
    buf = _window(st, "b", source, length + 1)
    if len(buf) <= length or _isna(source):
        return NA
    prev = list(buf)[:-1]
    return 100.0 * sum(1 for v in prev if not _isna(v) and v <= source) / length


def ta_correlation(st, ctx, source1, source2, length):
    length = int(length)
    a = _window(st, "a", source1, length)
    b = _window(st, "b", source2, length)
    if len(a) < length or any(_isna(x) for x in a) or any(_isna(x) for x in b):
        return NA
    ma, mb = sum(a) / length, sum(b) / length
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    return NA if va == 0 or vb == 0 else cov / math.sqrt(va * vb)


def ta_wpr(st, ctx, length):
    hh = ta_highest(st.setdefault("h", {}), ctx, ctx.high, length)
    ll = ta_lowest(st.setdefault("l", {}), ctx, ctx.low, length)
    if _na_guard(hh, ll) or hh == ll:
        return NA
    return 100 * (ctx.close - hh) / (hh - ll)


def ta_kc(st, ctx, series, length, mult, useTrueRange=True):
    basis = ta_ema(st.setdefault("b", {}), ctx, series, length)
    rng = _true_range(ctx, True) if useTrueRange else ctx.high - ctx.low
    r = ta_ema(st.setdefault("r", {}), ctx, rng, length)
    if _na_guard(basis, r):
        return (basis, NA, NA)
    return (basis, basis + r * mult, basis - r * mult)


def ta_kcw(st, ctx, series, length, mult, useTrueRange=True):
    b, u, l = ta_kc(st, ctx, series, length, mult, useTrueRange)
    return NA if _na_guard(b, u, l) or b == 0 else (u - l) / b


def ta_bbw(st, ctx, series, length, mult):
    b, u, l = ta_bb(st, ctx, series, length, mult)
    return NA if _na_guard(b, u, l) or b == 0 else (u - l) / b


def ta_median(st, ctx, source, length):
    buf = _sma_window(st, source, length)
    if buf is None:
        return NA
    v = sorted(buf)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def ta_range(st, ctx, source, length):
    hh = ta_highest(st.setdefault("h", {}), ctx, source, length)
    ll = ta_lowest(st.setdefault("l", {}), ctx, source, length)
    return NA if _na_guard(hh, ll) else hh - ll


def ta_tsi(st, ctx, source, short_length, long_length):
    prev = st.get("p", NA)
    st["p"] = source
    m = source - prev if not _na_guard(source, prev) else NA
    a = ta_ema(st.setdefault("a2", {}), ctx, ta_ema(st.setdefault("a1", {}), ctx, m, long_length), short_length)
    b = ta_ema(st.setdefault("b2", {}), ctx, ta_ema(st.setdefault("b1", {}), ctx, NA if _isna(m) else abs(m), long_length), short_length)
    return NA if _na_guard(a, b) or b == 0 else a / b


def ta_cog(st, ctx, source, length):
    buf = _sma_window(st, source, length)
    if buf is None:
        return NA
    s = sum(buf)
    num = sum(buf[-1 - i] * (i + 1) for i in range(len(buf)))
    return NA if s == 0 else -num / s


def ta_cmo(st, ctx, series, length):
    prev = st.get("p", NA)
    st["p"] = series
    m = series - prev if not _na_guard(series, prev) else NA
    u = math_sum(st.setdefault("u", {}), ctx, NA if _isna(m) else max(m, 0.0), length)
    d = math_sum(st.setdefault("d", {}), ctx, NA if _isna(m) else -min(m, 0.0), length)
    return NA if _na_guard(u, d) or u + d == 0 else 100 * (u - d) / (u + d)


def ta_max(st, ctx, source):
    if not _isna(source):
        st["m"] = source if "m" not in st else max(st["m"], source)
    return st.get("m", NA)


def ta_min(st, ctx, source):
    if not _isna(source):
        st["m"] = source if "m" not in st else min(st["m"], source)
    return st.get("m", NA)


def ta_obv(st, ctx):
    return ctx.ta_obv


def ta_accdist(st, ctx):
    return ctx.ta_accdist


def ta_percentile_nearest_rank(st, ctx, source, length, percentage):
    buf = _window(st, "b", source, int(length))
    if len(buf) < length:
        return NA
    v = sorted(x for x in buf if not _isna(x))
    if not v:
        return NA
    k = max(int(math.ceil(percentage / 100.0 * len(v))) - 1, 0)
    return v[min(k, len(v) - 1)]


def ta_percentile_linear_interpolation(st, ctx, source, length, percentage):
    buf = _window(st, "b", source, int(length))
    if len(buf) < length:
        return NA
    v = sorted(x for x in buf if not _isna(x))
    if not v:
        return NA
    pos = percentage / 100.0 * (len(v) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def ta_mode(st, ctx, source, length):
    buf = _window(st, "b", source, int(length))
    if len(buf) < length:
        return NA
    counts = {}
    for x in buf:
        counts[x] = counts.get(x, 0) + 1
    best = max(counts.values())
    return min(k for k, c in counts.items() if c == best)


def ta_rci(st, ctx, source, length):
    buf = _sma_window(st, source, length)
    if buf is None:
        return NA
    n = len(buf)
    vals = list(buf)[::-1]  # newest first
    order = sorted(range(n), key=lambda i: -vals[i])
    rank = [0] * n
    for r, i in enumerate(order):
        rank[i] = r + 1
    d = sum((i + 1 - rank[i]) ** 2 for i in range(n))
    return (1 - 6 * d / (n * (n * n - 1))) * 100


def _unsupported_var(name):
    def f(st, ctx, *a, **k):
        raise NotImplementedError(f"{name} is not supported yet")
    return f


ta_wad = ta_pvt = ta_nvi = ta_pvi = ta_iii = ta_wvad = _unsupported_var("this ta.* variable")


# ---- strings
def str_split(s, sep):
    return [] if s is None else s.split(sep)


def str_substring(s, begin_pos, end_pos=None):
    return None if s is None else (s[int(begin_pos):] if end_pos is None else s[int(begin_pos):int(end_pos)])


def str_pos(s, sub):
    if s is None:
        return NA
    i = s.find(sub)
    return NA if i < 0 else i


def str_match(s, regex):
    import re as _re
    m = _re.search(regex, s or "")
    return m.group(0) if m else ""


def str_repeat(s, repeat, separator=""):
    return separator.join([s] * int(repeat))


def str_trim(s):
    return None if s is None else s.strip()


def math_random(min=0.0, max=1.0, seed=None):
    import random as _r
    return _r.uniform(min, max)


# ---- arrays (extra)
def array_fill(a, value, index_from=0, index_to=None):
    end = len(a) if index_to is None else int(index_to)
    for i in range(int(index_from), end):
        a[i] = value


def array_concat(a, b):
    a.extend(b)
    return a


def array_join(a, separator=","):
    return separator.join(str_tostring(x) for x in a)


def array_median(a):
    v = sorted(x for x in a if not _isna(x))
    if not v:
        return NA
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def array_percentile_nearest_rank(a, percentage):
    """Manual: value such that `percentage` % of the array values are <= it (nearest rank)."""
    v = sorted(x for x in a if not _isna(x))
    if not v or _isna(percentage):
        return NA
    k = max(int(math.ceil(percentage / 100.0 * len(v))) - 1, 0)
    return v[min(k, len(v) - 1)]


def array_percentile_linear_interpolation(a, percentage):
    v = sorted(x for x in a if not _isna(x))
    if not v or _isna(percentage):
        return NA
    pos = percentage / 100.0 * (len(v) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def array_range(a):
    v = [x for x in a if not _isna(x)]
    return NA if not v else max(v) - min(v)


def array_abs(a):
    return [abs(x) if not _isna(x) else x for x in a]


def array_every(a):
    return all(bool(x) for x in a)


def array_some(a):
    return any(bool(x) for x in a)


def array_lastindexof(a, v):
    for i in range(len(a) - 1, -1, -1):
        if a[i] == v:
            return i
    return -1


array_new_color = array_new_label = array_new_line = array_new_box = array_new_string
array_new_linefill = array_new_table = array_new_polyline = array_new_string


def array_sort_indices(a, order="order.ascending"):
    return sorted(range(len(a)), key=lambda i: a[i], reverse=(order == "order.descending"))


def array_variance(a, biased=True):
    n = len(a)
    if n == 0:
        return NA
    m = sum(a) / n
    ss = sum((v - m) ** 2 for v in a)
    return ss / n if biased else ss / (n - 1)


def array_percentrank(a, index):
    v = a[int(index)]
    return 100.0 * sum(1 for x in a if x <= v) / len(a)


def array_mode(a):
    if not a:
        return NA
    counts = {}
    for x in a:
        counts[x] = counts.get(x, 0) + 1
    best = max(counts.values())
    return min(k for k, c in counts.items() if c == best)


def array_binary_search(a, v):
    try:
        return a.index(v)
    except ValueError:
        return -1


def array_binary_search_leftmost(a, v):
    """Arrays manual: index of the value if found, else the first index to the left of
    where the value would be (-1 if it would come first).  Array sorted ascending."""
    import bisect
    if _isna(v):
        return NA
    i = bisect.bisect_left(a, v)
    return i if i < len(a) and a[i] == v else i - 1


def array_binary_search_rightmost(a, v):
    """Index of the value if found (its last occurrence), else the first index to the
    right of where the value would be."""
    import bisect
    if _isna(v):
        return NA
    i = bisect.bisect_right(a, v)
    return i - 1 if i > 0 and a[i - 1] == v else i


def array_standardize(a):
    """New array of standardized elements: (x - mean) / stdev (array.stdev default)."""
    if not a:
        return []
    m = sum(a) / len(a)
    sd = array_stdev(a)
    return [(x - m) / sd if sd else NA for x in a]


# ---- maps (dict)
def map_new(*a, **k):
    return {}


def map_put(m, key, value):
    old = m.get(key, NA)
    m[key] = value
    return old


def map_get(m, key):
    return m.get(key, NA)


def map_contains(m, key):
    return key in m


def map_keys(m):
    return list(m.keys())


def map_values(m):
    return list(m.values())


def map_size(m):
    return len(m)


def map_remove(m, key):
    return m.pop(key, NA)


def map_clear(m):
    m.clear()


def map_copy(m):
    return dict(m)


# ---- timeframe / ticker
def timeframe_in_seconds(ctx, timeframe=None):
    tf = timeframe or ctx.timeframe_period
    return tf_seconds(tf)


def tf_seconds(tf):
    tf = str(tf).upper()
    unit = tf[-1] if tf[-1] in "SDWM" else ""
    n = tf[:-1] if unit else tf
    n = int(n) if n else 1
    return n * {"S": 1, "": 60, "D": 86400, "W": 604800, "M": 2628003}[unit]


def timeframe_from_seconds(seconds):
    s = int(seconds)
    if s % 604800 == 0:
        return f"{s // 604800}W"
    if s % 86400 == 0:
        return f"{s // 86400}D"
    if s % 60 == 0:
        return str(s // 60)
    return f"{s}S"


def ticker_new(prefix, ticker, *a, **k):
    return f"{prefix}:{ticker}"


HA_PREFIX = "HA|"


def ticker_heikinashi(symbol):
    """Heikin Ashi ticker id: request.security() on it builds HA candles from the symbol's bars."""
    return symbol if str(symbol).startswith(HA_PREFIX) else HA_PREFIX + str(symbol)


NONSTD_PREFIX = "NONSTD|"


def _nonstd(kind):
    def f(symbol, *a, **k):
        return f"{NONSTD_PREFIX}{kind}|{symbol}"
    f.__name__ = f"ticker_{kind}"
    return f


ticker_renko = _nonstd("renko")
ticker_linebreak = _nonstd("linebreak")
ticker_kagi = _nonstd("kagi")
ticker_pointfigure = _nonstd("pointfigure")


def _fundamentals(name):
    def f(ctx, *a, **k):
        w = getattr(ctx, "warnings", None)
        if w is not None and name not in w:
            w.append(f"{name}(): no fundamentals data source; returns na")
        return NA
    f.__name__ = name.replace(".", "_")
    return f


request_earnings = _fundamentals("request.earnings")
request_dividends = _fundamentals("request.dividends")
request_splits = _fundamentals("request.splits")


def ticker_standard(symbol=None):
    return symbol[len(HA_PREFIX):] if isinstance(symbol, str) and symbol.startswith(HA_PREFIX) else symbol


def timeframe_change(ctx, timeframe):
    """true on the first chart bar of a new `timeframe` period."""
    ts = ctx.A["time"]
    if len(ts) < 2:
        return True
    return _tf_key(ctx, timeframe, ts[-1]) != _tf_key(ctx, timeframe, ts[-2])


def _tf_key(ctx, timeframe, t):
    tf = str(timeframe or ctx.timeframe_period).upper()
    unit = tf[-1] if tf[-1] in "SDWM" else ""
    n = int(tf[:-1] or 1) if unit else int(tf)
    if unit in ("", "S"):
        return t // (n * (60000 if unit == "" else 1000))
    d = _dt(ctx, t)
    if unit == "D":
        return (d.date().toordinal() - 1) // n
    if unit == "W":
        return (d.date().toordinal() - d.isoweekday() + 1) // (7 * n)
    return (d.year * 12 + d.month - 1) // n


def ticker_modify(tickerid, *a, **k):
    return tickerid


def syminfo_prefix(ctx, symbol=None):
    return ctx.syminfo_prefix


def f_time_close(ctx, timeframe=None, *a, **k):
    return ctx.time_close


def f_weekofyear(ctx, time, timezone=None):
    if _isna(time):
        return NA
    return _dt(ctx, time, timezone).isocalendar()[1]


# ---- strategy trade introspection (extra)
def strategy_closedtrades_entry_time(ctx, i):
    return ctx.broker.closed[int(i)].entry_time


def strategy_closedtrades_exit_time(ctx, i):
    return ctx.broker.closed[int(i)].exit_time


def strategy_closedtrades_commission(ctx, i):
    return ctx.broker.closed[int(i)].commission


def strategy_closedtrades_entry_id(ctx, i):
    return ctx.broker.closed[int(i)].entry_id


def strategy_closedtrades_entry_comment(ctx, i):
    return ctx.broker.closed[int(i)].entry_comment


def strategy_closedtrades_exit_comment(ctx, i):
    return ctx.broker.closed[int(i)].exit_comment


def strategy_opentrades_entry_comment(ctx, i):
    return ctx.broker.open[int(i)].entry_comment


def strategy_opentrades_max_drawdown(ctx, i):
    return ctx.broker.open[int(i)].max_drawdown


def strategy_opentrades_max_runup(ctx, i):
    return ctx.broker.open[int(i)].max_runup


def strategy_opentrades_profit_percent(ctx, i):
    t = ctx.broker.open[int(i)]
    return 100.0 * strategy_opentrades_profit(ctx, i) / (t.entry_price * t.qty)


def strategy_closedtrades_exit_id(ctx, i):
    return ctx.broker.closed[int(i)].exit_signal


def strategy_closedtrades_max_runup(ctx, i):
    return ctx.broker.closed[int(i)].run_up


def strategy_closedtrades_max_drawdown(ctx, i):
    return ctx.broker.closed[int(i)].drawdown


def strategy_closedtrades_profit_percent(ctx, i):
    return ctx.broker.closed[int(i)].pnl_pct


def _trade_val(t):
    return abs(t.entry_price * t.qty) or NA


def strategy_closedtrades_max_drawdown_percent(ctx, i):
    """Reference Manual: max drawdown / (entry price x quantity) x 100."""
    t = ctx.broker.closed[int(i)]
    return div(100.0 * t.drawdown, _trade_val(t))


def strategy_closedtrades_max_runup_percent(ctx, i):
    t = ctx.broker.closed[int(i)]
    return div(100.0 * t.run_up, _trade_val(t))


def strategy_opentrades_max_drawdown_percent(ctx, i):
    t = ctx.broker.open[int(i)]
    return div(100.0 * t.max_drawdown, _trade_val(t))


def strategy_opentrades_max_runup_percent(ctx, i):
    t = ctx.broker.open[int(i)]
    return div(100.0 * t.max_runup, _trade_val(t))


def strategy_opentrades_entry_time(ctx, i):
    return ctx.broker.open[int(i)].entry_time


def strategy_opentrades_entry_id(ctx, i):
    return ctx.broker.open[int(i)].entry_id


def strategy_opentrades_commission(ctx, i):
    return ctx.broker.open[int(i)].entry_comm


def strategy_convert_to_account(ctx, value):
    return value * ctx.broker.rate() if ctx.broker.fx is not None else value


def strategy_convert_to_symbol(ctx, value):
    return value / ctx.broker.rate() if ctx.broker.fx is not None else value


def strategy_default_entry_qty(ctx, fill_price):
    return ctx.broker.default_qty(fill_price)


def str_replace(source, target, replacement, occurrence=0):
    """Replace the `occurrence`-th (0-based) occurrence of `target`."""
    if _isna(source) or not target:
        return source
    start = -1
    for _ in range(int(occurrence) + 1):
        start = source.find(target, start + 1)
        if start < 0:
            return source
    return source[:start] + replacement + source[start + len(target):]


def str_format_time(ctx, time, format="yyyy-MM-dd'T'HH:mm:ssZ", timezone=None):
    """str.format_time(): date/time pattern letters y M d H h m s S a E Z, quoted literals."""
    if _isna(time):
        return ""
    if _isna(time):
        return NA
    d = _dt(ctx, time, timezone)
    out, i, f = [], 0, format
    while i < len(f):
        c = f[i]
        if c == "'":
            j = f.find("'", i + 1)
            j = len(f) if j < 0 else j
            out.append(f[i + 1:j] or "'")
            i = j + 1
            continue
        j = i
        while j < len(f) and f[j] == c:
            j += 1
        n = j - i
        if c == "y":
            out.append(str(d.year)[-2:] if n == 2 else str(d.year))
        elif c == "M":
            out.append(d.strftime("%B") if n >= 4 else d.strftime("%b") if n == 3 else f"{d.month:0{n}d}")
        elif c == "d":
            out.append(f"{d.day:0{n}d}")
        elif c == "H":
            out.append(f"{d.hour:0{n}d}")
        elif c == "h":
            out.append(f"{(d.hour % 12) or 12:0{n}d}")
        elif c == "m":
            out.append(f"{d.minute:0{n}d}")
        elif c == "s":
            out.append(f"{d.second:0{n}d}")
        elif c == "S":
            out.append(f"{d.microsecond // 1000:03d}"[:n])
        elif c == "a":
            out.append("AM" if d.hour < 12 else "PM")
        elif c == "E":
            out.append(d.strftime("%A") if n >= 4 else d.strftime("%a"))
        elif c == "Z":
            z = d.strftime("%z")
            out.append(z if z else "+0000")
        else:
            out.append(f[i:j])
        i = j
    return "".join(out)


NEEDS_CTX = {"str.format_time", "request.footprint", "request.earnings", "request.dividends", "request.splits", "timeframe.change", 
    "timeframe.in_seconds", "syminfo.prefix", "time_close", "weekofyear",
    "strategy.closedtrades.entry_time", "strategy.closedtrades.exit_time",
    "strategy.closedtrades.commission", "strategy.closedtrades.entry_id",
    "strategy.closedtrades.exit_id", "strategy.closedtrades.entry_comment", "strategy.closedtrades.exit_comment", "strategy.opentrades.entry_comment", "strategy.opentrades.max_drawdown", "strategy.opentrades.max_runup", "strategy.opentrades.profit_percent", "strategy.closedtrades.max_runup",
    "strategy.closedtrades.max_drawdown", "strategy.closedtrades.profit_percent",
    "strategy.closedtrades.max_drawdown_percent", "strategy.closedtrades.max_runup_percent",
    "strategy.opentrades.max_drawdown_percent", "strategy.opentrades.max_runup_percent",
    "strategy.opentrades.entry_time", "strategy.opentrades.entry_id",
    "strategy.opentrades.commission", "strategy.convert_to_account",
    "strategy.convert_to_symbol", "strategy.default_entry_qty",
    "timestamp", "year", "month", "dayofmonth", "dayofweek", "hour", "minute", "second",
    "time", "math.round_to_mintick",
    "strategy.closedtrades.profit", "strategy.closedtrades.entry_price",
    "strategy.closedtrades.exit_price", "strategy.closedtrades.entry_bar_index",
    "strategy.closedtrades.exit_bar_index", "strategy.closedtrades.size",
    "strategy.opentrades.entry_price", "strategy.opentrades.size",
    "strategy.opentrades.profit", "strategy.opentrades.entry_bar_index",
}


# Pine's documented parameter name for collection ids is `id`; accept it as a keyword everywhere.
_KW_ALIASES = {"value": ("v", "x", "val", "value"), "index": ("i", "idx", "index"),
               "index_from": ("i", "start", "a"), "index_to": ("j", "end", "b"),
               "initial_value": ("init", "initial_value", "v"), "key": ("k", "key"),
               "size": ("n", "size"), "order": ("order",), "id2": ("b", "other")}


def _accept_id_kw(fn):
    import inspect
    try:
        params = list(inspect.signature(fn).parameters)
    except (TypeError, ValueError):
        return fn
    if not params:
        return fn
    first = params[0]

    def wrapper(*args, **kw):
        for k in list(kw):
            if k in params:
                continue
            if k == "id":
                kw[first] = kw.pop(k)
                continue
            for alias in _KW_ALIASES.get(k, ()):
                if alias in params and alias not in kw:
                    kw[alias] = kw.pop(k)
                    break
        return fn(*args, **kw)
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


for _n in list(globals()):
    if _n.startswith(("array_", "map_", "matrix_")) and callable(globals()[_n]) and not isinstance(globals()[_n], type):
        globals()[_n] = _accept_id_kw(globals()[_n])


# Out-of-range or na trade numbers yield na (instead of raising) for the per-trade accessors.
def _safe_trade_accessor(fn):
    def wrapper(ctx, *args, **kw):
        if args and isinstance(args[0], (int, float)) and args[0] < 0:
            return NA
        try:
            return fn(ctx, *args, **kw)
        except (IndexError, ValueError, TypeError, OverflowError):
            return NA
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


for _n in list(globals()):
    if _n.startswith(("strategy_opentrades_", "strategy_closedtrades_")) and callable(globals()[_n]):
        globals()[_n] = _safe_trade_accessor(globals()[_n])
del _n


# A `na` length / index argument makes the result na instead of raising.
def _na_arg_guard(fn):
    def wrapper(*args, **kw):
        try:
            return fn(*args, **kw)
        except ValueError as e:
            if "NaN" in str(e):
                return NA
            raise
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


for _n in list(globals()):
    if _n.startswith(("ta_", "array_get", "array_set", "array_slice", "array_remove", "array_insert",
                      "math_round", "str_substring", "str_repeat")) and callable(globals()[_n]):
        globals()[_n] = _na_arg_guard(globals()[_n])
del _n


# =====================================================================
# matrices (Pine reference: matrix.* — row-major, reference type)
# =====================================================================
class PineMatrix:
    __slots__ = ("m",)

    def __init__(self, rows):
        self.m = rows

    def __repr__(self):
        return f"matrix({self.m})"


def matrix_new(rows=0, columns=0, initial_value=NA):
    r = 0 if _isna(rows) else int(rows)
    c = 0 if _isna(columns) else int(columns)
    return PineMatrix([[initial_value] * c for _ in range(r)])


def _mx_idx(n, i, what):
    i = int(i)
    if i < 0 or i >= n:
        raise IndexError(f"matrix {what} index {i} is out of bounds (size {n})")
    return i


def matrix_get(m, row, column):
    r = m.m[_mx_idx(len(m.m), row, "row")]
    return r[_mx_idx(len(r), column, "column")]


def matrix_set(m, row, column, value):
    r = m.m[_mx_idx(len(m.m), row, "row")]
    r[_mx_idx(len(r), column, "column")] = value


def matrix_rows(m):
    return len(m.m)


def matrix_columns(m):
    return len(m.m[0]) if m.m else 0


def matrix_elements_count(m):
    return matrix_rows(m) * matrix_columns(m)


def matrix_fill(m, value, from_row=0, to_row=None, from_column=0, to_column=None):
    to_row = len(m.m) if to_row is None or _isna(to_row) else int(to_row)
    to_column = matrix_columns(m) if to_column is None or _isna(to_column) else int(to_column)
    for i in range(int(from_row), to_row):
        for j in range(int(from_column), to_column):
            m.m[i][j] = value


def matrix_row(m, row):
    return list(m.m[_mx_idx(len(m.m), row, "row")])


def matrix_col(m, column):
    j = _mx_idx(matrix_columns(m), column, "column")
    return [r[j] for r in m.m]


def matrix_copy(m):
    return PineMatrix([list(r) for r in m.m])


def matrix_add_row(m, row=None, array_id=None):
    row = len(m.m) if row is None or _isna(row) else int(row)
    vals = list(array_id) if array_id is not None else [NA] * matrix_columns(m)
    m.m.insert(row, vals)


def matrix_add_col(m, column=None, array_id=None):
    column = matrix_columns(m) if column is None or _isna(column) else int(column)
    for i, r in enumerate(m.m):
        r.insert(column, array_id[i] if array_id is not None else NA)


def matrix_remove_row(m, row=None):
    row = len(m.m) - 1 if row is None or _isna(row) else int(row)
    return m.m.pop(row)


def matrix_remove_col(m, column=None):
    column = matrix_columns(m) - 1 if column is None or _isna(column) else int(column)
    return [r.pop(column) for r in m.m]


def _mx_vals(m):
    return [v for r in m.m for v in r]


def matrix_max(m):
    v = [x for x in _mx_vals(m) if not _isna(x)]
    return max(v) if v else NA


def matrix_min(m):
    v = [x for x in _mx_vals(m) if not _isna(x)]
    return min(v) if v else NA


def matrix_avg(m):
    v = _mx_vals(m)
    return NA if not v or any(_isna(x) for x in v) else math.fsum(v) / len(v)


# =====================================================================
# request.footprint (Reference Manual): volume footprint built from tick data with
# buy/sell aggressor flags.  No such public data source exists for this runtime, so the
# request returns na on every bar (scripts are expected to guard with na(fp)); every
# footprint/volume_row accessor on na returns na.
# =====================================================================
def request_footprint(ctx=None, ticks_per_row=None, va_percent=70, imbalance_percent=300):
    if ctx is not None and not getattr(ctx, "_fp_warned", False):
        ctx._fp_warned = True
        w = getattr(ctx, "warnings", None)
        if isinstance(w, list):
            w.append("request.footprint(): no footprint (tick aggressor) data available -> na")
    return NA


def _na_accessor(*a, **k):
    return NA


for _n in ("buy_volume", "sell_volume", "delta", "total_volume", "poc", "vah", "val",
           "get_row_by_price", "rows"):
    globals()["footprint_" + _n] = _na_accessor
for _n in ("up_price", "down_price", "buy_volume", "sell_volume", "delta", "total_volume",
           "has_buy_imbalance", "has_sell_imbalance"):
    globals()["volume_row_" + _n] = _na_accessor
