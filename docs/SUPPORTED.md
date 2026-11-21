# Coverage (v0.2)

## Language
| Feature | Status |
|---|---|
| `//@version=5/6`, `//@` annotations, comments | ✅ |
| Legacy v1–v4 scripts: bare `rsi/ema/sma/...`, `security`, `study`, `iff`, `offset`, `input(type=integer/bool/source...)`, bare colours/`long`/`short`, `when=`, `long=` args, `switch` as a variable name (<v5), `label(na)` casts | ✅ |
| String literals wrapped across lines inside a call | ✅ |
| Indentation blocks, line wrapping, multi-statement lines (`a = 1, b = 2`) | ✅ |
| Literals int/float/string/bool/color(#RRGGBB[AA]), `na` | ✅ |
| Operators (arith, comparison, `and/or/not`, ternary, history `[]`), precedence per manual | ✅ |
| Declarations with `var` / `varip`, type + qualifier (`series float x`), `float[]`, `array<float>` | ✅ (types used for info only) |
| `:=`, `+= -= *= /= %=` | ✅ |
| Tuple declaration `[a, b] = f()` and tuple returns | ✅ |
| `if / else if / else` as statement and as value; `switch` (with/without subject) | ✅ |
| `for i = a to b by s`, `for x in arr`, `for [i, x] in arr`, `while`, `break`, `continue` | ✅ (loop end evaluated once) |
| User functions: single-line / block, default params, kwargs, per-call-site state | ✅ |
| History on any expression (`(a+b)[1]`, `ta.sma(...)[1]`) | ✅ |
| Method-call syntax on arrays (`arr.push(x)`) | ✅ |
| User-defined types (`type`, defaults, `.new/.copy`, field read/write), `method`, `enum` | ✅ |
| Function overloading (by arity / named args / first-arg type) | ✅ |
| `import` of published libraries, `export` | ❌ (clear error) |
| Generics on user functions | ❌ |
| Strict v6 type checking / qualifier checking (const/simple/series) | ❌ (lenient) |

## Built-ins
* **ta**: sma ema rma wma vwma tr (var + fn) atr rsi highest lowest highestbars lowestbars crossover
  crossunder cross change mom roc stdev variance dev bb macd supertrend cum barssince valuewhen
  rising falling pivothigh pivotlow; also math.sum, fixnan.
* **math**: abs ceil floor round(+precision) max min avg sqrt pow log log10 exp sign trig
  todegrees toradians round_to_mintick, pi/e/phi.
* **general**: na nz int float bool timestamp (all forms) time() (chart tf), year/month/... vars and fns.
* **str**: tostring format length contains upper lower replace_all tonumber startswith endswith.
* **color**: constants, new, rgb, r/g/b/t, from_gradient (approx.).
* **array**: new*/from/push/pop/get/set/size/clear/sum/avg/max/min/shift/unshift/insert/remove/
  includes/indexof/slice/copy/first/last/sort/reverse/stdev.
* **input**: input, input.int/float/bool/string/source/timeframe/session/color/symbol/time/price/
  text_area — return default, overridable by var name, title or index.
* **visual**: plot recorded per title; plotshape/plotchar/bgcolor/fill/hline/label/line/box/table/
  alertcondition are accepted and ignored; `alert()` recorded.
* **strategy**: `strategy()` settings; entry/order/close/close_all/exit/cancel/cancel_all;
  position_size, position_avg_price, equity, netprofit, openprofit, closedtrades, opentrades,
  grossprofit/loss, win/loss trades, max_drawdown; closedtrades.*/opentrades.* (subset).
* **request.security** (v0.2): same symbol higher timeframe aggregated from chart bars (minutes
  epoch-aligned, D/W/M in exchange time zone), other symbols via `Engine(extra_data=...)` or a
  `data_loader`; `lookahead_off` returns the last completed HTF bar except on the HTF bar's last chart
  bar; `lookahead_on` the period's final value. The expression is compiled into its own stateful
  function evaluated on the HTF series; chart variables it references are re-evaluated from their
  definitions; user functions that contain `request.security` are expanded at each call site so
  their arguments are evaluated on the HTF. Lower timeframes ❌.
* **time(tf, session)** with sessions `HHMM-HHMM[,..][:days]` incl. overnight; `time('D')` etc.
* **str.format_time**, **timestamp("1 Jan 2024 00:00 +0000")** (RFC 2822 / ISO 8601 strings).
* more ta (v0.2): stoch cci mfi sar linreg hma alma swma dmi vwap percentrank correlation wpr kc kcw bbw
  median range tsi cog cmo max min obv accdist percentile_* mode rci; map.*, str.split/substring/...
* **strategy** (v0.2): trailing stops (`trail_price`/`trail_points` + `trail_offset`), OCA cancel/reduce,
  `strategy.risk.allow_entry_in / max_position_size / max_drawdown`; other risk rules warn and are
  ignored; exits fill once per entry (partial `qty_percent` of the entry's traded quantity);
  `strategy.close()` with no open entry of that id is ignored (Reference Manual).
* ❌ library imports, matrix, request.security_lower_tf / earnings / financial, ticker.renko etc.,
  bar magnifier, calc_on_every_tick / calc_on_order_fills, intrabar realtime recalculation.
