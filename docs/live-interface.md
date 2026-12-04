# Shared live-trading interface v1

This is the contract a host (Python `LiveSession`, or a later C# host such as
Algo_Trader) uses to run a strategy against a live or replayed market.
`schemas/live-interface.v1.json` is the frozen wire shape. Field names, enum
values and the semantics below are the contract; surrounding words can be
longer, the names cannot change.

`pine2py ir` emits JSON IR (`irVersion` 1, `schemas/ir.v1.json`) that a C#
process can execute with no Python at runtime. How that executor must step
bars and ticks is `docs/ir-live-semantics.md`.

## Owner decisions

1. **Order timing.** The strategy declares `BarClose` or `Tick`
   (`calc_on_every_tick`). BarClose evaluates on each confirmed bar. Tick
   evaluates on every tick and again when the bar confirms. Intents carry
   `timing`: `ThisBarClose`, `NextBarOpen` or `Intrabar`.
2. **Stops and targets, per order.** `stopMode` `Local`: the engine watches
   price and, when its fill rules trigger, emits a `Market` intent.
   `stopMode` `Broker`: the engine emits a resting `Stop`, `Limit` or
   `StopLimit` for the venue to hold. `strategy.exit` stop, limit and trail
   map onto those (a bracket is two OCO intents, not one stop-limit; an
   entry that sets both `stop` and `limit` is a `StopLimit`). The host
   chooses the mode per order (`stopModes` by order name, otherwise the
   session `stopMode`, default `Local`).
3. **IR is versioned and executable without this process.** `irVersion` is 1.
   Golden vectors in `testdata/golden/live-v1/` are `(IR, bars) → intents`.
4. **Theoretical position wins.** The engine fills itself with the existing
   OHLC rules. Venue fills and positions are recorded and reconciled. They
   never overwrite strategy state.
5. **This repository only.** The C# host is a later consumer of these files.

## Lifecycle

`LiveStrategy` (Python `Protocol` / `ABC`; `LiveSession` is the reference):

| method | behaviour |
|---|---|
| `initialize(config)` | Required: `strategyId`, `symbols`, `series` (`id` `Data1`/`Data2`…, `interval` minutes or `D`/`W`, optional `symbol`), `mode` `BarClose`\|`Tick`, `maxBarsBack`, `pointValue` (decimal string), `sessionTemplateId`. Optional: `stopMode`, `stopModes` (order name → `Local`\|`Broker`), `timeOffset`, `timezone` (IANA), `initialCapital`, `marginLong`, `marginShort`, plus the other optional host fields in the schema (`tickSize`, `commissionPerFill`, …). |
| `warmup(history)` | `history` maps series id → bars. Replays them, **discards intents**, builds theoretical position and script state. |
| `on_bar(seriesId, bar)` | One **confirmed** bar. Wire `bar` is `{time, open, high, low, close, volume}` with an ISO-8601 `time` and decimal strings. Returns intents. Only the primary series (`series[0]`, `Data1`) runs the script. Other series are stored for `request.security`. |
| `on_tick(seriesId, tick)` | **Tick mode only.** Wire `tick` is `{time, price, volume?}`. The engine keeps the forming bar. Returns intents. |
| `on_fill(fill)` | `{intentId, price, qty, time}`. `qty` is a decimal string. Recorded for slippage. Theoretical position is unchanged. |
| `reconcile(brokerPosition)` | `{symbol, qty}` (decimal `qty`, optional `avgPrice` and `time`). Returns `{theoreticalQty, brokerQty, drift, suggestedAction}`. `drift` is `brokerQty - theoreticalQty`. `suggestedAction` is `None` or `Review`. No auto-correction. |
| `save_state()` / `restore_state(blob)` | JSON object with required `version` (integer) and `engine` (`"pine2py"` or `"pl2cs"`). Any other properties are engine-specific. Restore then continue equals an uninterrupted run. |
| `position()` | `{qty, avgEntry, openEntries, marketPosition}`. `qty` and `avgEntry` are decimal strings (`avgEntry` is `"0"` when flat). `marketPosition` is `Flat`, `Long`, or `Short`. `openEntries` is entry ids, oldest first. |

`prime(history)` is a Python helper, not a wire method: it loads a finished
file the way `Engine.run` does (full-series `request.security`,
`barstate.islastconfirmedhistory`) without stepping. `pine2py live-replay`
uses it so a file replay matches a batch backtest. A realtime session does
not prime; it only sees bars that have arrived.

## Intents

`intentId` is deterministic: `strategyId:barIndex:orderName:seq` with `seq`
starting at 1 for each `(barIndex, orderName)`.

`OrderIntent` fields:

| field | values |
|---|---|
| `kind` | `order` |
| `intentId` | string as above |
| `action` | `Buy`, `Sell`, `SellShort`, `BuyToCover` |
| `qty` | decimal string (positive; `"1"` is a whole contract) |
| `orderType` | `Market`, `Limit`, `Stop`, `StopLimit` |
| `price` | decimal string. Limit price, or `"0"` when this intent has no limit price |
| `stopPrice` | decimal string. Stop price, or `"0"` when this intent has no stop price |
| `timing` | `ThisBarClose`, `NextBarOpen`, `Intrabar` |
| `stopMode` | `Local` or `Broker` |
| `orderName` | Pine order id (`close_all` for `strategy.close_all`) |
| `fromEntry` | entry id for an exit, or `""` |
| `ocoGroup` | shared group for an exit bracket, or `""` |
| `validity` | `OneBar` (market) or `GTC` (resting) |
| `replacesIntentId` | previous intent this order modifies, or `""` |

`CancelIntent` is `{kind: "cancel", intentId}` — `intentId` is the order being
cancelled, not a new id.

Actions (netting account; a reversal is two intents, cover then open):

| situation | action |
|---|---|
| open or add long | `Buy` |
| open or add short | `SellShort` |
| close long | `Sell` |
| close short | `BuyToCover` |

Timing:

| situation | timing |
|---|---|
| market placed on a confirmed bar, `process_orders_on_close` false | `NextBarOpen` |
| market placed on a confirmed bar, `process_orders_on_close` true | `ThisBarClose` |
| any order placed on an unconfirmed tick | `Intrabar` |
| resting stop/limit placed on a confirmed bar | `NextBarOpen`, or `ThisBarClose` when `process_orders_on_close` |
| local stop/limit/trail actually triggers on the bar path | `Intrabar` (or `ThisBarClose` if the fill is in the close phase) |

A market intent is emitted on the bar that **places** the order. The host
sends a `NextBarOpen` market before the next bar exists, which is when the
theoretical model fills it. Waiting until that next bar has closed — and
sending only `target_position - venue_position` — was the previous runner,
and it was one bar late.

`Local` protective orders are not sent when the script calls `strategy.exit`.
When the engine's fill rules trigger, one `Market` intent is emitted and the
theoretical position updates at the model's price. `Broker` protective orders
are sent when placed (once a quantity and a price exist; `profit`/`loss`
offsets wait until the entry price is known). A fill of a broker order does
not emit a second market. The other leg of an OCO bracket is a `CancelIntent`.
A trailing stop is watched by the engine. In `Broker` mode a trail that
already has an active stop price is sent as a `Stop` and replaced when the
script re-issues it; if it fires before a resting stop was sent, the engine
emits a `Market` so the venue cannot stay open.

## Prices and timestamps

JSON prices and quantities are decimal strings (an exponent is allowed; whole
numbers are written without one, so `"1"` is a quantity of one). Timestamps
on the wire — bar `time`, tick `time`, fill `time` — are exchange-local
ISO-8601 with a numeric offset or `Z`
(`2020-01-01T00:00:00.000+00:00`). The Python runtime still stores bar open
times as epoch milliseconds and converts at the JSON boundary.

## Position, fills, reconcile

`on_fill` appends the venue report and, when the intent has a theoretical
price, a slippage of `brokerPrice - theoreticalPrice`. `position()`, open
trades and pending orders are untouched.

`reconcile` returns `drift = brokerQty - theoreticalQty`. `suggestedAction`
`Review` means a human or a later policy should look; this version does not
flatten, resize or rewrite state.

## Replay CLI

```bash
pine2py live-replay strategy.pine --data bars.csv --warmup 100 --stop-mode Broker
```

Prints one JSON object per stepped bar: `seriesId`, `barIndex`, `time`
(ISO-8601), `intents`. `--stream` does not preload future bars
(`request.security` sees only bars received). Without `--stream` the file is
primed so theoretical trades match `pine2py backtest`.

## What changed relative to the v0 runner

`LiveRunner` and `PaperAdapter` sit on this session.

- Intents replace the single post-bar market of size `theoretical - paper`.
- A `NextBarOpen` market is handed to the adapter on the signal bar. The paper
  adapter holds it and fills it at the next `on_bar` open, which is the
  theoretical fill, not the close of the fill bar.
- `request.security` during `step` no longer requires `Engine.run` to have set
  `ctx.all_bars`. Bars received so far are aggregated. The current bar is the
  last bar of its higher-timeframe period only when the next chart bar would
  fall in the next period. A finished backtest still treats the final bar of
  the file as last, which is why a realtime feed can disagree with a backtest
  on an unfinished higher-timeframe period and nowhere else (gapless session).
