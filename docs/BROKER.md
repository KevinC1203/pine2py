# Broker emulator

Implements the order-fill model described in the TradingView User Manual ("Strategies"):

* Market orders fill at the next bar's open; with `process_orders_on_close=true` at the close of the
  bar where they were created.
* Stop/limit orders are evaluated along open → nearer extreme → other extreme → close; a gap past
  the price fills at the open.
* `strategy.entry` respects `pyramiding` and reverses an opposite position; `strategy.order` nets.
* Closing is FIFO; partial closes split trades and pro-rate the entry commission.
* Sizing: fixed / cash / percent_of_equity. For percent sizing the commission is included so that
  value + commission fits in the allotted equity (`q = E·pct / (price·(1+c))`), computed at order
  creation with the bar close.
* Equity = initial capital + net profit + open profit, where open profit already deducts the entry
  commission.
* Margin: `margin_long/short` (v6 default 100 %, v5 default 0 %). Margin calls follow the manual's
  algorithm (Available = Equity − MVS·ratio; Loss = Available/ratio; cover = TRUNCATE(Loss/price);
  liquidate 4 × cover), checked at the open and at both intrabar extremes.

* Exits (`strategy.exit`): limit/stop/profit/loss and trailing stops. A trailing stop activates when
  price reaches `trail_price` (or entry ± `trail_points` ticks) and then trails the best price by
  `trail_offset` ticks along the intrabar path; re-issuing the exit every bar keeps the trailing state.
  An exit id fills at most once per entry; `qty_percent` is a share of the entry's traded quantity.
* OCA groups: `strategy.oca.cancel` removes the other orders of the group when one fills,
  `strategy.oca.reduce` reduces them by the filled quantity.
* `strategy.close()` / `close_all()` are ignored when no matching entry is open at the moment of the
  call (Reference Manual).
* Risk: `allow_entry_in` (opposite entries only close), `max_position_size`, `max_drawdown`
  (flattens and stops new entries).

## Profiles (instrument precision is not public per symbol)

| profile | qty rounding | margin-call size | use |
|---|---|---|---|
| `tv` (default) | floor to `qty_step` (1e-6) | truncate to `qty_step`, ×4 (manual) | best reading of the manual |
| `reference` | floor(q/step + 0.19) | ceil(4·cover) to 1 unit | empirical fit kept for comparison; not a TradingView rule |

`tools/compare_trades.py` diffs a pine2py trades CSV against another trades CSV or a TradingView
List of Trades export. Private exports are not part of this repository.

## Behaviours covered by `tests/test_tv_parity.py`

These are engine rules. They are not a record of any particular script's results.

* **Qty step is per instrument** (`SymbolInfo.mincontract`). Default and explicit quantities are
  floored to it. A zero quantity is skipped.
* **Percent-of-equity sizing**: unit price = close ± slippage for market orders when margin is
  required; equity is marked at the close. With margin 0 the unit price is the tick-rounded close.
* **Cash sizing** buys `floor(cash / price)` and ignores commission. It does not add slippage,
  including when margin is required.
* **Limit/stop prices snap to mintick away from the market** (sell limit / buy stop up, buy limit /
  sell stop down). The script still sees full feed precision; fills are quoted on the tick grid.
* **Slippage** applies to market, stop, trailing, and margin-call fills, never to limit fills.
* **Exit comments**: `comment_profit` / `comment_loss` / `comment_trailing` chosen by the fill kind.
* **A fully closed entry cancels its pending `strategy.exit` orders.**
* **An exit for an entry that is neither open nor pending is dropped** at the end of the bar that
  issued it.
* **Exit quantity reservation**: exits on the same entry reserve quantity in creation order. A later
  full-size exit gets nothing left to fill.
* **Explicit exit quantity** is floored to the qty step.
* **Fractional `trail_offset`** is truncated to whole ticks. A zero-tick offset fills at the
  activation level. Re-issuing an exit with a moved `trail_price` restarts the trail. On one price
  leg, the level reached first (trail or fixed stop/limit) fills.
* **Unfunded entries are skipped** when margin of the order exceeds equity minus margin in use.
* **Limit/stop entries** that are not yet marketable are sized at their own order price. A
  marketable limit is sized at the close, like a market order.
* **Margin call**: manual formula. A cover that truncates to 0 still liquidates one whole unit,
  and never less than one quantity step. The decision uses the raw path price; the fill carries
  slippage.
* `time_close` = open time + timeframe (calendar month for `M`).
* `time(tf, "America/New_York")`: a string that is not a session does not restrict bars.
* **History of `strategy.*` variables** exists on every bar, independent of lazy `and` / `or`.
* `ta.crossover` / `crossunder` with an `na` previous value is false. `!=` with `na` is false.
* `request.security(..., ignore_invalid_symbol=true)` on an unresolvable symbol returns `na`.
  `request.footprint()` returns `na`.
* **calc_on_order_fills** (User Manual): after every fill the script runs again with non-`varip`
  state rolled back. Orders from that execution fill on the remaining OHLC ticks. A market order
  placed by the execution that follows a fill at the open fills at that same open, once; the next
  order from that chain fills on the next tick and is sized there.
* **Account currency** (User Manual): when it differs from the chart, monetary values use the rate
  supplied by the host (`fx_rate`). Cash commissions are account-currency amounts.
* `label.all` / `line.all` / `box.all` drop the oldest object past `max_*_count`. UDT field
  defaults that read the bar are evaluated at `T.new()`. `alias.method(x, ...)` calls an exported
  method as a function.
* On a 24×7 session, `barstate.islastconfirmedhistory` is the bar before the last loaded bar.
* Chart timeframe can be inferred from fill timestamps when the export's timeframe label disagrees
  with those timestamps (including a coarser daily or weekly grid).
