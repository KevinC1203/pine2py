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
| `reference` | floor(q/step + 0.19) | ceil(4·cover) to 1 unit | **empirical fit** to `data/st_trades_full.csv` (black-box reference); not a TradingView rule |

## Validation status — SuperTrend STRATEGY, BINANCE:BTCUSDC 4h, 16,381 bars
* `--profile reference`: **48/48 trades identical** (entry/exit time, prices, qty, P&L) to the black-box
  reference; net profit 138,743,624.15.
* `--profile tv`: same 39 position entries/exits, no margin-call splits (qty floored), net 138,772,042.18.

Open questions only a TradingView export can settle: qty precision/rounding for BTCUSDC,
whether TV issues the tiny margin calls at all with 100 % margin and 100 % equity sizing, and
TV's exact signal labels. Run `tools/compare_trades.py ours.csv tv_export.csv` once the List of
Trades is exported (TV format is recognised).

## TradingView export findings (tests/tv_validation, black-box ground truth)
Established from the 200 Strategy Tester exports in `/workspace/tv_export` (see
`tests/tv_validation/REPORT.md`, regression tests in `tests/test_tv_parity.py`); these supersede the
`reference` profile fit above — the default `tv` profile implements them.
* **Qty step is per instrument** (`SymbolInfo.mincontract`, e.g. BINANCE:BTCUSDT 1e-5, BYBIT:BTCUSDT.P 1e-3,
  COINBASE:ETHUSD 1e-4); default *and* explicit quantities are floored to it, zero qty orders are skipped.
* **Percent-of-equity sizing**: unit price = close ± slippage for market orders, equity marked at close.
* **Limit/stop prices snap to mintick away from the market** (sell limit / buy stop up, buy limit / sell stop down).
* **Slippage** applies to market, stop and trailing fills, never to limit fills.
* **Exit comments**: `comment_profit` / `comment_loss` / `comment_trailing` chosen by the fill kind.
* **A fully closed entry cancels its pending `strategy.exit` orders** (a re-opened entry with the same id
  does not inherit a stale stop).
* **Margin call**: manual formula (cover = TRUNCATE(loss / price) to the qty step, ×4); when the cover
  truncates to 0, TV liquidates **one whole unit** (capped at the position) — fits all margin calls of
  the 100%-margin strategies in the exports (BTC 0.001, XAUUSD 0.01, stocks/futures 1).
* `time_close` = open time + timeframe (calendar month for `M`); `trade_start` gating ignores orders
  placed before the report's first bar.
* Not modelled: account-currency conversion (USDT→USD at the previous daily rate), unexported strategy
  inputs and leverage/margin settings, `calc_on_order_fills`.
* **Feed precision vs fill grid** (TgXEkOq4, BITSTAMP:BTCUSD tick 1): scripts see the feed's full
  precision (a stop of `high + 50` on 79675.27 becomes a buy stop at 79726), fills are quoted on the
  tick grid (`round_fills`, nearest tick) and market-order sizing uses the close on that grid.
* **Explicit exit/close qty** is floored to the qty step (partial exits leave the remainder open).
* **Fractional `trail_offset`** is truncated to whole ticks.
* **Unfunded entries are skipped**: with margin > 0, an entry whose margin (qty × placing close ×
  margin %) exceeds equity minus margin in use is not opened (2CFPtrWZ, fixed 1 BTC).
* **Limit/stop entries are sized at their own order price** (percent-of-equity; 4bBrEQ7T).
* `time(tf, "America/New_York")`: a string that is not a session does not restrict bars.

### Further export findings (run 9)

* **Margin-call fills carry slippage.** The liquidation decision uses the raw path price
  (open / first extreme / second extreme); the fill is `slippage` ticks against the
  position (IWsVZZLF: every margin call at open/high/low ± 2 ticks).  `margin_call_slippage`.
* **Exit quantity reservation.** Exits on the same entry reserve its quantity in creation
  order; a later full-size exit gets nothing and never fills (1tMfiPij: `TP L` never fills
  after the full-size `SL/TSL L`).  `exit_qty_reservation`.
* **Zero-cover liquidation** is one whole unit but never less than one quantity step.
* **History of strategy.* variables** (`strategy.position_size[1]`, `strategy.opentrades[1]`)
  exists on every bar, independent of lazy `and`/`or` or branches; recorded by the engine
  before each script execution (4W7XgwiP 0 -> 79.5 % time match, Y9ppyIk2 6 % -> 100 %,
  jPrnA45h 65 % -> 95.5 %).
* `ta.crossover/crossunder` with an na previous value is **false** (an alternative
  "not (prev a > prev b)" reading breaks psPN4gHb/yTiTmBLU/IWsVZZLF; rejected).
* `request.security(..., ignore_invalid_symbol=true)` on an unresolvable symbol -> na.
* `request.footprint()` -> na (no public footprint data); accessors on na -> na.

### Batch-3 findings (run 11-12; 100 Binance/Coinbase strategies)

* **calc_on_order_fills = true** (TV manual, Strategies / calc_on_order_fills): after every
  fill tick the script executes again with non-`varip` state rolled back to the bar's
  committed state; `close`/`high`/... keep the bar's final values; orders placed by such an
  execution fill on the remaining ticks of the same bar (market orders on the next OHLC tick,
  stop/limit orders from the fill price on).  `Broker.on_bar_cof`, `Engine._step_cof`;
  `META["varip"]` lists the attributes that are not rolled back.  CQU0ksVC 0.7 % -> 85.6 %.
* **Account currency** (TV manual, Strategies / Currency): when the report currency differs
  from the chart currency every monetary value is multiplied by the *previous daily* rate
  (`Engine(fx_rate=fn(time_ms))`): P&L, open profit/equity; account money is divided by it
  for sizing; cash commissions are account money.  USDT->USD: previous UTC day's Coinbase
  USDT-USD close matches TV to 5 decimals (pWT8wmAC 3.7 % -> 89 %); fiat legs use Yahoo
  daily FX (approximate; 6TTej4aZ JPY near 97 %).
* **Cash sizing ignores commission**: `default_qty_type=cash` buys `floor(cash / price)`
  (4DkeA0yv 74.233 = 1000 / 13.471); percent-of-equity keeps `money / (price * (1 + c))`.
* **Sizing slippage needs a margin requirement**: with `margin_* = 0` (v5 default) market
  entries are sized at the tick-rounded close without slippage (JqHBw7D3, 5fFW7vOH,
  4b2zWsyX); with margin > 0 at close ± slippage (71yKm18B, psPN4gHb, IWsVZZLF).
* Margin checks at the fill tick follow automatically (4DkeA0yv: liquidation at the entry
  fill price once the cash sizing uses the full 1000).
* Harness: symbol mintick = most common per-strategy precision; chart timeframe inferred
  from fill times when the export's Timeframe contradicts them (aZu9nEeK "4H" -> 1m);
  `COINBASE:<B>USDC` = Coinbase `<B>-USD` (books merged; b6zu2RjR 99.7 %), Binance COIN-M
  (`<B>USD.P` -> dapi `<B>USD_PERP`), Coinbase INTX perps via Advanced Trade public candles.

### Batch-3 findings, part 2 (run 15)

* **Trailing stop vs fixed stop/limit on one leg**: the level the price path reaches first
  fills (6hnGTVTM: a short's trail stop 231.17 on the low->high leg before its fixed stop
  247.61).  Previously the fixed levels were always checked first.
* **Cash sizing never carries slippage**, also with a margin requirement (JBkhGG04 v6,
  margin 100, slippage 2: 100 cash at close 8.07 -> 12.3915).
* `label.all` / `line.all` / `box.all` / ... arrays (oldest removed past max_*_count);
  UDT field defaults reading the bar are evaluated at `T.new()`; `alias.method(x, ...)`
  calls an exported library method as a function.
