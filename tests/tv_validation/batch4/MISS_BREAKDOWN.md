# Batch 4: why ~6 % of TV trades fail "time+price" (full period)

"time+price strict" means the same direction, entry bar and exit bar, with entry and exit prices within 1/2 tick;
quantity and P&L are ignored. The data comes from `tools/tv_missbreak.py out/miss.json`, which runs every batch-4
strategy and classifies each TV closed trade. Engine is unchanged (9671797).

- In scope: 47 strategies that ran, 10,731 TV trades. 10,073 pass (93.9 %) and **658 fail (6.13 %)**.
- Not run (not in the 10,731): 3 strategies, 325 TV trades.
  - 7iXGREAx, 148 trades: imports TradingView/ZigZag/7, whose source isn't available.
  - bOcHnaiQ, 154 trades, and OvE4qQgh, 23 trades: they need years of 1-minute bars. The downloads were still
    unfinished at 17:10 (Asia/Taipei), so there is no result.

## By cause

| cause | strategies | failing TV trades | share of 10,731 | of which downstream of a root (cascade) | engine-fixable? |
|---|---|---|---|---|---|
| (a) no result / not transpiled | 3 | 325 (not in scope) | - | - | no (library / data) |
| (b) wrong or external inputs | 3 | 254 | 2.37 % | 249 | no |
| (g) symbol | 2 | 226 | 2.11 % | ~218 | no |
| (c) feed / bar data | 8 | 108 | 1.01 % | 57 | no |
| (e) price only, right bars | 7 | 51 | 0.48 % | 0 | partly |
| (d) timing, entry/exit a bar early or late | 10 | 19 | 0.18 % | (in the 23 below) | unknown, maybe |
| total in scope | 33 | **658** | **6.13 %** | **~547 (83 %) are downstream of ~111 root divergences** | |

(d) and (e) together: 70 failing trades from 47 roots, 23 of them downstream.

## Per strategy (failing trades; entry-time / exit-time / price-only)

| id | TV trades | fail | entry / exit / price | runs (roots) | cause |
|---|---|---|---|---|---|
| Z9O5w3SG | 199 | 199 | 197 / 2 / 0 | 1 | (g) symbol: TV fills range 59.43–331.79 (e.g. 72.13 on 2020-02-25) in US stock-session hours; ours is BINANCE:BTCUSDT (9455.69 that day). Looks like a US stock, possibly AAPL (not verified). The script also uses chart.left/right_visible_bar_time. |
| kzNfzrTV | 198 | 118 | 110 / 8 / 0 | 3 | (b) input "Fear & Greed Source" = another indicator's plot (`4dqCuw$15`), so we can only feed close. The first qty difference is at #21 (0.061398 vs 0.061415); we run out of position and stop trading after 120 trades. |
| oc2K8Hkq | 82 | 82 | 82 / 0 / 0 | 1 | (b) inputs are another indicator's plots (`sX6t0P$1` ...); we get 0 trades. |
| sN5HznKE | 54 | 54 | 54 / 0 / 0 | 1 | (b) the report's input snapshot belongs to a different script version. |
| wZaUyI1j | 1347 | 37 | 1 / 1 / 35 | 26 | (c) 2016–19 Coinbase daily bars: open/close 1-tick differences (2017-02-06 open TV 11.28 vs ours 11.27; 2017-01-20 close 10.62 vs TV-implied 10.63). |
| tDChqhhR | 34 | 27 | 23 / 1 / 3 | 7 | (g) COINBASE:BTCUSDC.P (INTX): no probed venue matches. |
| tyxnetZ2 | 22 | 22 | 22 / 0 / 0 | 1 | (c) TV's DERIBIT:ETHDVOL differs from Deribit's public DVOL. Ours is <= 60 on 2023-01-06 and we enter then; TV's first trade is 2023-02-25. |
| hVnRPlWE | 409 | 22 | 0 / 1 / 21 | 10 | (e) exit stop levels off by 1–11 ticks (computed from 2H bars built from 1H); (d) one exit 2 bars late (#13, 2024-02-12 02:00 TV vs 06:00 ours). |
| lGXPh60w | 523 | 20 | 10 / 7 / 3 | 14 | (c) MA crosses one bar off on 30m bars built from 15m (e.g. TV long 2024-03-29 14:30, ours 2024-03-30 01:30). |
| u5R6y8cl | 472 | 12 | 1 / 1 / 10 | 5 | (c) 2017 Binance ETHUSDT 4H: entry 2017-09-04 12:00 TV 289.92 vs ours 286.34 (open). |
| aVzNdTMg | 1346 | 12 | 4 / 0 / 8 | 11 | (e) entry at the bar open, TV 7–36 ticks off (2023-11-06 11:00 TV 1896.67 vs ours 1896.48): Coinbase hourly open values. (d) 4 entries a bar early or late (2022-07-25 18:00 ours vs 19:00 TV). |
| RwdDiWV5 | 1299 | 10 | 1 / 0 / 9 | 9 | (e) trailing exits 1 tick off (2023-10-20 10:00 TV 1617.70 vs ours 1617.69). See the engine candidate below. |
| xx3enmiW | 57 | 7 | 0 / 1 / 6 | 3 | (e) exit 1–97 ticks off; (d) one exit 9 days early (2017-07-27 vs 2017-08-05; 2017 Coinbase data). |
| wVNfdkHu | 67 | 7 | 7 / 0 / 0 | 1 | (c) TV trades from 2015-03-25; Coinbase public BTC-USD daily history starts 2015-07-20. |
| tE6a5fXq | 45 | 5 | 5 / 0 / 0 | 1 | (c) same: TV's first trade is 2015-01-23. |
| RcF7t6Am | 150 | 4 | 0 / 0 / 4 | 4 | (e) entry at the open 1 tick off (2021-02-23 16:00 TV 48632.4 vs ours 48632.5): Binance futures 4H open. |
| HERuuRt5 | 173 | 4 | 2 / 2 / 0 | 2 | (d) a reversal 11 h late (2024-06-05 02:00 TV vs 13:00 ours). |
| nhsUBtUD | 86 | 3 | 3 / 0 / 0 | 1 | (c) TV trades from 2015-10-12, inside the early Coinbase history. |
| ybr8iE0K | 263 | 3 | 0 / 1 / 2 | 3 | (d) one exit 4 min early on 5m; (e) 2 exit prices. |
| rZRYUxLb | 11 | 2 | 2 / 0 / 0 | 1 | (d) TV's first long 2025-03-26 21:00 is missing in ours. |
| qTLZE7rM | 52 | 2 | 1 / 1 / 0 | 1 | (d) a reversal one 2m bar early (10:10 ours vs 10:12 TV). |
| mpjNqADq | 216 | 2 | 2 / 0 / 0 | 2 | (c) 2017–19 Binance data. |
| gIm9xHJ1 | 631 | 2 | 1 / 1 / 0 | 1 | (d) a reversal 25 min late (5m). |
| g8K8TeeU | 57 | 1 | 1 / 0 / 0 | 1 | (d) a missed entry (2025-08-07 09:15). |
| b4HV7iJR | 149 | 1 | 0 / 0 / 1 | 1 | (e) entry at the open 1 tick off (2018-02-10 TV 8683.92 vs ours 8683.93). |

## Top 5 contributors: root divergence

1. **Z9O5w3SG (199):** TV `S 2020-02-25 20:30 72.13 -> 2020-03-02 15:30 70.36 q=138`; ours `S 2020-02-25 14:30 9455.69`.
   TV traded a different instrument (see above).
2. **kzNfzrTV (118):** #21 TV `Q1 Bull Sell 1% q=0.061398`, ours `q=0.061415`. The external Fear & Greed input is replaced by close.
3. **oc2K8Hkq (82):** TV `S 2021-03-24 20:00 52308.5`; ours has no trades. The inputs are another indicator's plots.
4. **sN5HznKE (54):** TV `L 2015-02-14 236.92 [Long]`; ours `S 2015-12-30 433.89 [Sell]`. The input snapshot is from another script version.
5. **wZaUyI1j (37, in 26 runs):** e.g. 2017-02-06 entry at the open, TV 11.28 vs ours 11.27. Coinbase daily bar values.

## Engine-fixable estimate

- **(d) timing, 19 trades:** no common mechanism identified. Most are reversals that are one bar early or late, likely
  from indicator values on slightly different bars. If all were fixed: at most +0.18 pt.
- **(e) price only, 51 trades:**
  - Most are fill-at-open values (aVzNdTMg, RcF7t6Am, b4HV7iJR) and levels computed from bars (hVnRPlWE), i.e.
    bar-data differences, not engine.
  - One candidate rule: a trailing exit first issued at the entry bar's close may start trailing from the highest
    high since entry (TV 1617.70 = the 09:00 entry bar's high 1617.90 minus 20 ticks), not from the issuing close
    (ours 1617.69). This touches about 10 trades (RwdDiWV5 and some of wZaUyI1j), so roughly +0.1 pt. It conflicts
    with the restart-from-close evidence when trail_price moves, so it was not implemented.
- **Total realistic engine gain:** about +0.1 to +0.3 pt on time+price strict. **About 5.4 of the 6.13 pts come from
  inputs, symbol or data** ((b) 2.37 + (g) 2.11 + (c) 1.01), plus the price-only cases caused by bar data.
