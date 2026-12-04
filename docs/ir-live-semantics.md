# IR v1 live semantics

A C# host executes `pine2py ir` output (`irVersion` 1, `schemas/ir.v1.json`)
directly. This document is the bar/tick contract that executor must match.
The Python `Engine` + `LiveSession` is the oracle: same IR, same bars, same
`LiveConfig` → same theoretical trades and the same intents as
`testdata/golden/live-v1/`.

Pine version (`version`) and IR version (`irVersion`) are different numbers.
`format_version` is the old name of `irVersion` and is also 1.

## Program shape

`Module` has `declaration` (`strategy` or `indicator` plus the `strategy()` /
`indicator()` arguments), `inputs`, `types`, `slots`, `functions`, `body`,
`builtin_hist`, `warnings`.

Slots (`storage`):

| storage | meaning |
|---|---|
| `local` | one execution, no history |
| `global` | top-level value read from a function |
| `persist` | `var` / `varip`, no history operator. `mode` is `var` or `varip`. |
| `series` | history via `x[n]`. A value is pushed the first time the slot is written on a bar; later writes on that bar overwrite. A branch that does not run does not advance that slot. |

`var` initialisers run once. The Python runtime uses a sentinel for "not yet
initialised"; an executor may use the same rule (evaluate the declaration's
value on the first bar the declaration is reached, then keep the variable).

Stateful calls (`ta.*`, `math.sum`, `fixnan`, user functions, `request.security`)
carry `callsite`, unique inside the enclosing function. State is a tree of
frames keyed by the call-site path, so two calls of `f()` do not share history.

`builtin_hist` lists `strategy.*` names the script indexes (`strategy.position_size[1]`).
The executor records those values **once per bar, before the script runs**,
after the open fills. Ticks of the same bar do not append another history row.

## Per-bar order (BarClose, and historical Tick)

Historical bars, including a primed file replay, execute once. `calc_on_every_tick`
does not add executions on historical bars.

For each confirmed bar, in order:

1. Roll the bar clock: `bar_index += 1`, append open/high/low/close/volume/time
   to the built-in series, update `hl2`/`hlc3`/`ohlc4`/`hlcc4`, session-day
   flags, `ta.obv` / `ta.accdist` / `ta.vwap`.
2. **Open fills, before the script.**
   - Market orders created on an earlier bar fill at this bar's **open**
     (slippage ticks against the order). With `process_orders_on_close` they
     already filled on the previous bar's close and are not here.
   - Walk the intrabar path `open → nearer extreme → other extreme → close`.
     A gap through a stop or limit fills at the open. Stop fills take slippage;
     limit fills do not. Prices snap to `mintick` away from the market
     (buy limit / sell stop down, sell limit / buy stop up).
   - Margin is checked at the open and at both extremes (see below).
3. Record `builtin_hist`.
4. Run the script (`body`) once with
   `barstate.isnew = true`, `barstate.isconfirmed = true`.
   On a historical replay `barstate.ishistory = true` and `barstate.isrealtime = false`.
   On a live confirmed bar they are false and true.
   `barstate.islast` is true only on the last bar of a primed series.
   `barstate.islastconfirmedhistory` is the bar before that last bar on a
   `24x7` session (the last bar otherwise). A live stream that has not been
   primed does not know this index.
5. **Close phase, after the script.**
   - An `strategy.exit` whose `from_entry` is not open and has no pending entry
     is dropped.
   - If `process_orders_on_close`: market orders fill at this close, and new
     stop/limit orders may fill at this close.
   - Otherwise stop/limit orders created on this bar wait for the next bar.
   - Mark equity at the close.

`calc_on_order_fills = true` adds extra script executions inside step 2. After
each fill the non-`varip` state rolls back to the snapshot taken at the start
of the bar's script, `varip` is kept, and the script runs again. Orders placed
by that execution can fill on the remaining OHLC ticks of the same bar. The
close execution (step 4) still runs once at the end, from the same rollback
snapshot. This is the single most stateful path in the model; the Python
oracle is `Broker.on_bar_cof`.

## Per-tick order (Tick mode, realtime)

`on_tick` is rejected in BarClose mode.

The forming bar's open is the first tick's price. Later ticks raise high,
lower low, and replace close. `bar_index` does not increase. Built-in series
for this bar are updated in place (the executor must be able to undo the
bar's contribution to `ta.obv`, `ta.vwap` and the day accumulator and reapply
it — the Python runtime snapshots those scalars before the first tick).

Each tick:

1. On the first tick of a bar, run the open-fill step against a bar whose
   high, low and close equal the tick (so only orders that trade at that
   price fill). Snapshot non-`varip` script state **after** that and **before**
   the script.
2. On later ticks, restore that snapshot (`var` and series roll back; `varip`
   does not), reprice the forming bar, and run stop/limit checks only for the
   price segment from the previous tick to this one. Orders created on this
   forming bar still follow the bar rules (they do not fill on a later tick
   of the same bar unless `process_orders_on_close` fills them at the confirm).
3. Run the script with `barstate.isrealtime = true`, `barstate.isconfirmed = false`,
   `barstate.isnew` true only on the first tick. Intents from this run have
   `timing = Intrabar`.
4. Broker fills are **not** rolled back. An order the script sent on tick 1
   stays working if tick 2 does not replace it.

`on_bar` for the same open time is the confirming execution: restore the
snapshot, set the final OHLCV, cover any high/low the ticks never traded,
run the script once with `isconfirmed = true` (this commits `var`), then the
close phase. `varip` increments on that execution as well. So two ticks plus
a confirm of one bar yield `var == committed_previous + 1` and
`varip == previous + 3`.

## `var` / `varip`

| | rolled back on each tick and on each `calc_on_order_fills` pass | committed |
|---|---|---|
| `var` | yes, to the value at the end of the previous confirmed bar | when the bar confirms |
| `varip` | no | every execution, including ticks |
| series written by the script | yes (the current bar's write is discarded and redone) | the confirming execution's write |
| broker position, fills, pending orders | no | when the fill rules say so |

## Series history

`na` is a distinct value (IEEE NaN for numbers, null for strings/colors/arrays).
Comparisons with `na` are false. `na` propagates through arithmetic.

`x[n]` on a series slot reads the value written `n` executions ago **of that
slot**, not `n` chart bars, when the write sits in a branch. `close[n]` and
the other built-in price series are chart bars.

History before the first write is `na`. Negative offsets are an error.
`maxBarsBack` is the minimum history a C# executor must retain; reads older
than that may return `na`. The Python oracle keeps the whole series so it can
match long backtests. An executor that truncates below `maxBarsBack` will
diverge.

## `request.security` alignment

Same symbol, higher timeframe, `lookahead_off` (the default):

- On a **primed / backtest** series the executor can see every bar. A chart
  bar that is not the last chart bar of its higher-timeframe period returns
  the **previous completed** HTF bar. The last chart bar of the period returns
  the period's own value (the HTF bar includes that chart bar's close). The
  last bar of a finite file is treated as last even if the period is not over.
  `lookahead_on` returns the period's final value on every chart bar of the
  period (it uses the future bars of that period).
- On a **realtime** series (`all_bars` was not primed) there is no future bar.
  Aggregate only bars received. The current bar is "last in the period" when
  adding one chart-timeframe to its open time lands in the next HTF period.
  Do **not** treat "no later bar has arrived yet" as end of period. On a
  gapless session this matches the backtest on every bar except an unfinished
  HTF period at the end of a finite file (the backtest's forced-last bar).
- The HTF expression is its own function (`Call.meta.fn`) with its own frame,
  evaluated on HTF bars in order so `ta.*` inside the expression stays
  continuous. Do not evaluate HTF bar `k` before `0 .. k-1`.
- A lower timeframe needs an auxiliary feed (`extra_data` / the host's Data
  series). Without it the call cannot be answered.
- `ignore_invalid_symbol = true` yields `na` (empty array for
  `security_lower_tf`) when the symbol cannot be resolved, instead of failing.
- Non-standard chart tickers (`Heikin Ashi` is supported by transforming the
  bars; renko/kagi/point-figure are not) have no public data.

`gaps_on` returns `na` when the same HTF value would repeat.
`gaps_off` repeats it.

## `strategy.*` orders and fills

Orders are created only by `strategy.entry`, `strategy.order`, `strategy.close`,
`strategy.close_all`, `strategy.exit`. `strategy.cancel` / `cancel_all` remove
pending entry, order and exit ids.

Identity: a new entry/order/exit with an existing id **replaces** the pending
one (`replacesIntentId`). A re-issued exit keeps its trailing-stop state when
the activation price did not change, and keeps its place in the exit queue.
Under FIFO a later `strategy.close` replaces an earlier pending close.

Quantity:

- `fixed`: the declared amount, floored to `qty_step` (default `1e-6`, or the
  instrument `mincontract` when the host set it). Zero is dropped.
- `cash`: `floor(cash / price)` at the sizing price. Commission is not subtracted.
- `percent_of_equity`: equity is marked at the close; the unit price is the
  close, shifted by slippage for a market order when margin is non-zero.
  Percent sizing reserves commission (`qty = money / (price * (1 + c))` for
  percent commission). Limit/stop entries that are not already marketable are
  sized at their own order price.

`strategy.entry` reverses an opposite position (close all, then open `qty`)
and obeys `pyramiding`. `strategy.order` nets and ignores pyramiding.
`strategy.close` is ignored when that entry is not open at the call.
`immediately = true` fills at the current close inside the call.

`strategy.exit` with both a limit (or `profit`) and a stop (or `loss`) is
OCO: the price reached first on the path wins, the other is cancelled.
`profit` / `loss` are tick offsets from the entry price (`mintick`).
`qty_percent` is a share of the entry's original filled quantity.
Exits on one entry reserve quantity in creation order; a later full-size exit
gets nothing. An exit id fills at most once per entry. When an entry is fully
closed its pending exits are cancelled.

Trailing (`trail_price` or `trail_points`, plus `trail_offset`): the stop
arms when price trades through the activation level, then tracks the best
price by `trail_offset` ticks (fractional offsets truncate to whole ticks).
A zero offset fills at the activation price. Re-issuing the exit every bar
keeps the trail state unless the activation level changed.

Fill price path and slippage are the broker rules in `docs/BROKER.md`. The
live layer does not replace them. It reports them:

- theoretical fill price/qty update position, cash, open trades;
- an intent is what the venue should have been sent;
- `on_fill` stores the venue's price for slippage and does not change position.

Margin call (only when `margin_long` or `margin_short` is positive; Pine v5
defaults those to 0, v6 to 100):

```
available = equity - abs(position) * price * margin%
loss      = available / margin%          # negative when a call is due
cover     = truncate(abs(loss) / price, qty_step)
size      = 4 * cover                    # at least one qty step when cover truncates to 0
```

The fill is `price` shifted by slippage against the position. This is an
engine-internal market, not a strategy intent. A host that does not model
margin will drift; `reconcile` reports it.

OCA `cancel` removes the other working orders of the group when one fills;
`reduce` subtracts the filled quantity. The corresponding intents are
`CancelIntent`s (or a replaced intent with a smaller qty).

## Intents an executor must emit

Use the same ids (`strategyId:barIndex:orderName:seq`) and the same
`timing` / `stopMode` / `action` rules as `docs/live-interface.md`.
Warmup executions produce the same theoretical state and **no** intents.
`save_state` + `restore_state` + the remaining bars must equal one run:
persist every slot, every call-site frame, the broker book (open trades,
pending orders, exit sequence numbers, trail state keyed to open trades),
and the bar history the script can index.

## Where a C# port usually diverges

These are part of the semantics, not optional polish. They are the places
the Python oracle is easy to mismatch:

- **Per-execution series.** History advances only when that slot is written.
  A `var` inside `if` that is false on this bar keeps the old value and does
  not grow. Rolling a tick back must restore both the value and the length.
- **`calc_on_order_fills` rollback** interleaved with the OHLC path, including
  the "one extra market at the same open" case. Snapshot `varip` out of the
  rollback or the two will not match.
- **Exit quantity reservation and "exit id fills once per entry"**, plus
  "a fully closed entry cancels its exits" so a later entry of the same id
  does not inherit the stop.
- **Trail state** is per open trade and survives a re-issue of the exit when
  the activation price is unchanged. The arming walk follows the same
  open → extreme → extreme → close path as stops, and on a single leg the
  nearer level (trail vs fixed stop) wins.
- **`request.security` realtime vs historical.** Primed files use the
  end-of-file "this bar is last" rule. A live feed must not. HTF `ta.*`
  state is a second frame and has to be replayed in HTF order; rebuilding
  it from the stored bars after `restore_state` is valid and must yield the
  same current value.
- **Calendar timeframes and the exchange timezone** (DST, weeks starting
  Monday, months) decide HTF period boundaries. Adding a fixed 86,400 seconds
  is wrong across a DST change; the Python `period_key` uses the exchange
  calendar for `D`/`W`/`M`.
- **`na` is not null** for numbers. Integer vs float division, `and`/`or`
  short-circuit (the history of `strategy.*` is still recorded even when a
  branch is skipped), and `for` loops whose end is inclusive.
- **Sizing price** depends on order type, whether the stop/limit is already
  marketable, margin, and commission type. Getting this wrong changes every
  percent-of-equity trade.
- **Heikin Ashi** `request.security` transforms the feed before aggregation.
  Renko, kagi, point-and-figure and footprint have no data; the documented
  result is `na` or a hard error as in the Python runtime, not a guessed bar.
