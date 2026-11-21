# pine2py vs TradingView: batch 4 (50 BTC/ETH strategies)

Generated 2026-11-21 17:10 (Asia/Taipei) by `tools/tv_validate.py --batch4`. Source: /workspace/tv_export/v3_6c0346dc/tradingview_strategies_batch4 (alignment_criteria.txt: trades, inputs and Strategy properties from the same published report snapshot; no truncated lists). Every input is set to its report value, every property to the snapshot value, and the backtest window to the report's date range (report_settings.dateRange.backtest). All numbers below are for these 50 strategies only.

Definitions (per closed TV trade; open trades excluded):
- **signal alignment** = TV trades for which one of our trades opens in the same direction on the same entry bar (multiset match on direction + entry time; exits, prices and quantities ignored).
- **time** = direction + entry bar + exit bar match; **full** = time match plus entry/exit price within ½ tick, quantity and net P&L; **near** = ±1 tick, 0.1 % qty, 1 % P&L.
- **transpiled** = the Pine source converts to Python and imports; **run ok** = it ran on public price data for the report's symbol/timeframe/window.

## Summary (batch 4 only)

| strategies | transpiled | run ok | TV trades (all) | TV trades (run ok) | signal alignment % | time % | full % | near % | 100 % | near >= 98 % | signal >= 90 % |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 47 | 47 | 11056 | 10731 | 95.1 | 94.8 | 52.6 | 67.3 | 19 | 25 | 38 |

Success rate (strategies): transpile 47/50 (94 %), run 47/50 (94 %), 100 % trade match 19/50, signal alignment >= 90 % 38/50.

Status counts: ok=47, timeout=2, transpile-fail=1

## Remaining unmatched trades by cause

| class | strategies | unmatched TV trades | share | strategies (unmatched) |
|---|---|---|---|---|
| feed | 8 | 2587 | 48 % | lGXPh60w (441), mpjNqADq (216), nhsUBtUD (86), tE6a5fXq (45), tyxnetZ2 (22), u5R6y8cl (469), wVNfdkHu (67), wZaUyI1j (1241) |
| engine | 13 | 1954 | 36 % | HERuuRt5 (4), Hrc7Gfqe (19), RcF7t6Am (141), RwdDiWV5 (10), aVzNdTMg (1063), b4HV7iJR (1), g8K8TeeU (6), gIm9xHJ1 (261), hVnRPlWE (377), qTLZE7rM (10), rZRYUxLb (3), xx3enmiW (55), ybr8iE0K (4) |
| no-data | 4 | 407 | 8 % | 7iXGREAx (148), OvE4qQgh (23), bOcHnaiQ (154), oc2K8Hkq (82) |
| symbol | 2 | 233 | 4 % | Z9O5w3SG (199), tDChqhhR (34) |
| window | 2 | 231 | 4 % | kzNfzrTV (177), sN5HznKE (54) |

## Per strategy

| id | symbol tf | status | TV | ours | signal | time | full | near | class | first divergence / error |
|---|---|---|---|---|---|---|---|---|---|---|
| CzdJSde0 | BINANCE:ETHUSDT 4H | ok | 27 | 27 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| G6KZH6HX | BINANCE:BTCUSDT 1H | ok | 339 | 339 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| LcA4mcE6 | BINANCE:BTCUSDT 1H | ok | 382 | 382 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| NvKkkxJk | BINANCE:BTCUSDT 1H | ok | 125 | 125 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| OmrCq7H3 | BINANCE:BTCUSDT 1D | ok | 100 | 100 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| SK7GiPg6 | BINANCE:ETHUSDT 1D | ok | 62 | 62 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| VcRiudNf | BINANCE:BTCUSDT 1D | ok | 350 | 351 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| asmZOvXE | BINANCE:BTCUSDT 5m | ok | 77 | 77 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| d1JxXpid | BINANCE:BTCUSDT 1D | ok | 33 | 33 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| egTb7TgJ | BINANCE:ETHUSDT 1D | ok | 34 | 34 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| f5tFaQMQ | OKX:BTCUSDT.P 12H | ok | 187 | 187 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| fERudxRt | BINANCE:ETHUSDC.P 1m | ok | 61 | 61 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| hl0xyZr7 | BINANCE:ETHUSDT.P 3H | ok | 113 | 113 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| kNBjxj7e | BINANCE:ETHUSDT.P 5m | ok | 84 | 85 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| ktAEAy0G | BINANCE:ETHUSDT.P 5m | ok | 98 | 98 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| nd8EpyQ5 | BINANCE:ETHUSDT.P 15m | ok | 87 | 87 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| rXKcOXbw | COINBASE:BTCUSD 1H | ok | 239 | 239 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| wgsvzsT3 | BINANCE:BTCUSDT 1D | ok | 1 | 1 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| wp0V0TVO | BINANCE:ETHUSDC.P 1m | ok | 46 | 46 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| xYFoVctF | BINANCE:BTCUSDT.P 1H | ok | 246 | 246 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| yFRb4ao7 | BINANCE:ETHUSDC 5m | ok | 7 | 7 | 100.0 | 100.0 | 100.0 | 100.0 |  |  |
| b4HV7iJR | BINANCE:BTCUSDT 1D | ok | 149 | 149 | 100.0 | 100.0 | 99.3 | 100.0 | engine: 1-tick price on one trade | #7: TV L 2018-02-10 00:00 8683.92 [Long] -> 2018-02-23 00:00 9815.55 [Long Exit] q=1.0 pnl=1131.63 / ours L 2018-02-10 00:00 8683.93 [Long] -> 2018-02-23 00:00 9815.55 [Long Exit] q=1 pnl=1131.62 |
| RwdDiWV5 | BINANCE:ETHUSDT.P 1H | ok | 1299 | 1301 | 99.9 | 99.9 | 99.2 | 99.7 | engine: 1-tick exit prices | #81: TV S 2023-03-06 02:00 1560.81 [Short] -> 2023-03-06 03:00 1560.18 [Exit Short] q=0.064 pnl=0.04031999999999243 / ours S 2023-03-05 23:00 1564.44 [Short] -> 2023-03-06 00:00 1564.21 [Exit Short] q |
| ybr8iE0K | COINBASE:BTCUSD 5m | ok | 263 | 263 | 100.0 | 99.6 | 98.5 | 98.9 | engine: few exit price / qty diffs | #66: TV L 2025-12-19 22:35 88265.86 [Long] -> 2025-12-20 00:00 87998.64 [Long Exit] q=0.226903 pnl=-68.63201 / ours L 2025-12-19 22:35 88265.86 [Long] -> 2025-12-20 00:00 87998.69 [Long Exit] q=0.2269 |
| HERuuRt5 | OKX:ETHUSDT.P 1H | ok | 173 | 173 | 98.8 | 97.7 | 97.7 | 97.7 | engine: 4 trades missing/shifted | #32: TV S 2024-06-04 01:00 3760.96 [Short] -> 2024-06-05 02:00 3824.14 [Long] q=0.0265 pnl=-1.8752751 / ours S 2024-06-04 01:00 3760.96 [Short] -> 2024-06-05 13:00 3821.11 [Long] q=0.0265 pnl=-1.7949 |
| g8K8TeeU | OKX:BTCUSDT.P 15m | ok | 57 | 57 | 98.2 | 98.2 | 89.5 | 89.5 | engine: 1 missing trade then qty drift | #51: TV L 2025-08-07 09:15 114856.5 [Long] -> 2025-08-07 10:30 116074.9 [Long Exit] q=0.008971 pnl=10.930266 / ours L 2025-08-07 17:00 116206.7 [Long] -> 2025-08-10 15:00 118990.9 [Long Exit] q=0.0088 |
| qTLZE7rM | COINBASE:BTCUSD 2m | ok | 52 | 52 | 98.1 | 96.2 | 80.8 | 96.2 | engine: 2 missing trades | #29: TV S 2025-04-23 03:36 93013.04 [Short] -> 2025-04-23 10:12 93469.87 [Long] q=0.005409 pnl=-2.824033591066431 / ours S 2025-04-23 03:36 93013.04 [Short] -> 2025-04-23 10:10 93550.5 [Long] q=0.0054 |
| Hrc7Gfqe | BINANCE:BTCUSDT.P 15m | ok | 91 | 89 | 97.8 | 97.8 | 79.1 | 79.1 | engine: TP1/TP3 partial-exit attribution and qty | #72: TV L 2026-06-07 14:45 61872.0 [Long] -> 2026-06-07 22:00 63625.4 [Long TP1] q=0.152045 pnl=257.05508 / ours L 2026-06-07 14:45 61872.0 [Long] -> 2026-06-07 22:00 63625.4 [Long TP3] q=0.202726 pnl |
| rZRYUxLb | COINBASE:BTCUSD 1H | ok | 11 | 10 | 81.8 | 81.8 | 72.7 | 81.8 | engine: 1 missing TP1 trade (11 trades) | #0: TV L 2025-03-26 21:00 87296.04 [Long] -> 2025-03-27 13:00 86520.51 [TP1] q=0.001145 pnl=-0.98749185 / ours L 2025-05-15 16:00 103287.25 [Long] -> 2025-05-16 16:00 104513.08 [TP1] q=0.000967 pnl=1. |
| gIm9xHJ1 | OKX:ETHUSDT.P 5m | ok | 631 | 632 | 99.8 | 99.7 | 58.6 | 99.7 | engine: sizing verified 632/632 against TV equity; drift cascades from one missing trade at #370 | #370: TV S 2025-11-11 23:05 3416.15 [Short] -> 2025-11-11 23:25 3428.84 [Long] q=2.9697 pnl=-37.685493 / ours S 2025-11-11 23:05 3416.15 [Short] -> 2025-11-11 23:50 3419.72 [Long] q=2.9697 pnl=-10.601 |
| aVzNdTMg | COINBASE:ETHUSD 1H | ok | 1346 | 1346 | 99.7 | 99.7 | 21.0 | 80.6 | engine: sizing verified (TV qty = pct x TV equity / (close x (1+comm)) for 1306/1346); qty drift is equity cascade after an entry one bar early at 2022-07-25 18:00 | #230: TV S 2022-07-25 19:00 1510.98 [SHORT] -> 2022-07-25 20:00 1494.89 [TP/SL Triggered] q=0.2762 pnl=4.194991611799977 / ours S 2022-07-25 18:00 1514.1 [SHORT] -> 2022-07-25 19:00 1510.98 [TP/SL Tri |
| lGXPh60w | COINBASE:ETHUSD 30m | ok | 523 | 522 | 98.1 | 96.7 | 15.7 | 16.6 | feed: sizing verified 523/523 against TV equity; drift cascades from 1-tick open differences (first #3 2238.93 vs 2238.92) | #3: TV L 2024-01-06 12:30 2238.93 [Long] -> 2024-01-06 22:30 2238.35 [Exit Long - Fast MA Below Slow MA] q=0.878 pnl=-4.440292 / ours L 2024-01-06 12:30 2238.92 [Long] -> 2024-01-06 22:30 2238.35 [Exi |
| kzNfzrTV | COINBASE:BTCUSD 1D | ok | 198 | 120 | 44.4 | 40.4 | 10.6 | 13.1 | window: input 'Fear & Greed Source' = another indicator's plot (4dqCuw$15); we can only feed close, so greed sells diverge (first qty diff #21, ours stops trading after 120 of 198) | #21: TV L 2020-10-02 00:00 10573.12 [Initial BTC Stack] -> 2021-01-23 00:00 32112.01 [Q1 Bull Sell 1%] q=0.061398 pnl=1322.4448 / ours L 2020-10-02 00:00 10573.12 [Initial BTC Stack] -> 2021-01-23 00: |
| wZaUyI1j | COINBASE:ETHUSD 1D | ok | 1347 | 1346 | 99.9 | 99.9 | 7.9 | 13.2 | feed: sizing verified: TV qty = 20 % x TV equity / our prior close for 1336/1348 trades; the 12 misses are 1-tick close differences in 2016-19 Coinbase daily bars (first: 2017-01-20 close 10.62 ours vs 10.63 implied), which cascade through equity | #106: TV L 2017-01-21 00:00 10.65 [Long] -> 2017-01-22 00:00 11.05 [Long Trailing Stop] q=19996.9702 pnl=7998.788080000007 / ours L 2017-01-21 00:00 10.65 [Long] -> 2017-01-22 00:00 11.05 [Long Traili |
| hVnRPlWE | COINBASE:ETHUSD 2H | ok | 409 | 409 | 100.0 | 99.8 | 7.8 | 96.1 | engine: risk-sized qty; drift cascades from an exit 2 bars late at #13 (2024-02-12 02:00 vs 06:00, 2H built from 1H) | #13: TV L 2024-02-09 10:00 2467.09 [L MACD] -> 2024-02-12 02:00 2494.29 [L Exit] q=2.5407 pnl=62.80435 / ours L 2024-02-09 10:00 2467.09 [L MACD] -> 2024-02-12 06:00 2494.7 [L Exit] q=2.5407 pnl=63.84 |
| RcF7t6Am | BINANCE:BTCUSDT.P 4H | ok | 150 | 155 | 100.0 | 100.0 | 6.0 | 44.7 | engine: qty ratio 1.019 (sizing) and 1-tick entry price | #4: TV L 2021-02-23 16:00 48632.4 [Long] -> 2021-02-23 20:00 45550.6 [SL] q=6.908123 pnl=-21614.768 / ours L 2021-02-23 16:00 48632.5 [Long] -> 2021-02-23 20:00 45550.6 [SL] q=6.908123 pnl=-21615.5 |
| xx3enmiW | COINBASE:ETHUSD 1D | ok | 57 | 58 | 100.0 | 98.2 | 3.5 | 10.5 | engine: qty drift (ratio 0.96); times 98.2 % | #2: TV S 2017-01-02 00:00 8.18 [Short] -> 2017-01-03 00:00 9.15 [S Exit] q=138.0626 pnl=-136.31334 / ours S 2017-01-02 00:00 8.18 [Short] -> 2017-01-03 00:00 9.15 [S Exit] q=138.0604 pnl=-136.311 |
| u5R6y8cl | BINANCE:ETHUSDT 4H | ok | 472 | 474 | 99.8 | 99.6 | 0.6 | 0.6 | feed: 2017 Binance ETHUSDT prices differ from TV (entry 135 ticks off) | #3: TV L 2017-08-29 12:00 356.76 [Long] -> 2017-09-04 04:00 309.09 [LX] q=3.6113 pnl=-172.39113 / ours L 2017-08-29 12:00 358.11 [Long] -> 2017-09-04 04:00 310.44 [LX] q=3.6113 pnl=-172.392 |
| mpjNqADq | BINANCE:BTCUSDT 4H | ok | 216 | 216 | 99.1 | 99.1 | 0.0 | 0.0 | feed: 2017 Binance BTCUSDT bars differ from TV: risk-sized qty off ~5 % | #0: TV S 2017-10-18 08:00 5267.36 [Short] -> 2017-10-20 16:00 5890.01 [Close entry(s) order Short] q=0.67772 pnl=-426.5193 / ours S 2017-10-18 08:00 5267.36 [Short] -> 2017-10-20 16:00 5890.01 [Close  |
| nhsUBtUD | COINBASE:BTCUSD 1D | ok | 86 | 83 | 96.5 | 96.5 | 0.0 | 0.0 | feed: TV trades from 2015 before the Coinbase public candle history; equity/qty path differs | #0: TV L 2015-10-12 00:00 249.01 [Long] -> 2015-11-11 00:00 337.14 [Close entry(s) order Long] q=40.157417 pnl=3539.0732 / ours L 2016-03-28 00:00 425.29 [Long] -> 2016-03-30 00:00 416.4 [Close entry( |
| wVNfdkHu | COINBASE:BTCUSD 24H | ok | 67 | 63 | 89.6 | 89.6 | 0.0 | 0.0 | feed: TV trades from early 2015 before Coinbase public history (qty ratio 32x) | #0: TV S 2015-03-25 00:00 245.99 [Sell] -> 2015-05-04 00:00 241.18 [Buy] q=32.515779 pnl=144.52037 / ours L 2016-09-04 00:00 601.23 [Buy] -> 2017-04-15 00:00 557.12 [Long Candle Trail Exit] q=13.29652 |
| tE6a5fXq | COINBASE:BTCUSD 1D | ok | 45 | 41 | 88.9 | 88.9 | 0.0 | 0.0 | feed: TV trades from early 2015 before the Coinbase public candle history | #0: TV L 2015-01-23 00:00 230.0 [LONG] -> 2015-01-31 00:00 229.0 [Close entry(s) order LONG] q=41.934029 pnl=-61.181747 / ours L 2015-10-10 00:00 244.44 [LONG] -> 2016-01-18 00:00 378.47 [Close entry( |
| tDChqhhR | COINBASE:BTCUSDC.P 30m | ok | 34 | 41 | 32.4 | 29.4 | 0.0 | 0.0 | symbol: COINBASE:BTCUSDC.P (Coinbase INTX perp): no probed public venue matches TV prices | #0: TV L 2025-01-05 20:00 98073.4 [Long] -> 2025-01-06 15:30 102142.8 [TP 🎯 5R] q=0.101913 pnl=404.52243 / ours L 2025-01-03 11:30 96712.7 [Long] -> 2025-01-06 14:30 100030.7 [TP 🎯 5R] q=0.103347 pnl= |
| Z9O5w3SG | BINANCE:BTCUSDT 1D (run 30) | ok | 199 | 1776 | 1.0 | 0.0 | 0.0 | 0.0 | symbol: TV fills range 59.43-331.79 (2020-02-25 72.13 ... 2026-09 325) in US-session hours: not BINANCE:BTCUSDT (ours 9455.69 on 2020-02-25); consistent with a US stock such as AAPL; also depends on chart.left/right_visible_bar_time | #0: TV S 2020-02-25 20:30 72.13 [SE] -> 2020-03-02 15:30 70.36 [SX-R] q=138.0 pnl=224.59637 / ours L 2020-01-07 18:30 8039.74 [LE] -> 2020-01-08 16:30 8212.95 [LX-R] q=1.242578 pnl=195.032 |
| 7iXGREAx | OKX:ETHUSDT.P 4H | transpile-fail | 148 |  |  |  |  |  | no-data: imports library TradingView/ZigZag/7; library source not available (clean-room), transpile fails | UnsupportedError: library TradingView/ZigZag/7 not found (provide its source via PINE2PY_LIBPATH or a resolver) (line 387, col None) |
| OvE4qQgh | BINANCE:BTCUSDT 2H | timeout | 23 |  |  |  |  |  | no-data: needs years of 1m bars for request.security_lower_tf; download did not finish in time | timeout: 1-minute lower-timeframe history (request.security_lower_tf / request.security '1') still downloading after >40 min; no result |
| bOcHnaiQ | BINANCE:ETHUSDT 1H | timeout | 154 |  |  |  |  |  | no-data: needs years of 1m bars for request.security("1"); download did not finish in time | timeout: 1-minute lower-timeframe history (request.security_lower_tf / request.security '1') still downloading after >40 min; no result |
| oc2K8Hkq | OKX:BTCUSDT.P 4H | ok | 82 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | no-data: inputs are source plots of another indicator on the chart (sX6t0P$1 ...); not reproducible | #0: TV S 2021-03-24 20:00 52308.5 [Short] -> 2021-03-29 08:00 57310.0 [Short RM] q=0.191168 pnl=-972.8912 / ours None |
| sN5HznKE | COINBASE:BTCUSD 1D | ok | 54 | 26 | 0.0 | 0.0 | 0.0 | 0.0 | window: report input snapshot belongs to a different script version (volume-impact inputs); source != report | #0: TV L 2015-02-14 00:00 236.92 [Long] -> 2015-02-14 00:00 259.87 [Trail Stop] q=2.114254 pnl=48.522129299999975 / ours S 2015-12-30 00:00 433.89 [Sell] -> 2015-12-30 00:00 433.8 [Bear Trail] q=1 pnl |
| tyxnetZ2 | COINBASE:ETHUSD 4H | ok | 22 | 1 | 0.0 | 0.0 | 0.0 | 0.0 | feed: TV DERIBIT:ETHDVOL series only gives signals 2023-02..2024-10; Deribit public DVOL is <=60 already 2023-01-06, so we enter first and diverge | #0: TV S 2023-02-25 12:00 1593.73 [Short] -> 2023-02-26 16:00 1623.21 [Long] q=1.0 pnl=-29.48 / ours L 2023-01-06 00:00 1255.59 [Long] -> 2023-01-06 08:00 1239.97 [Short] q=1 pnl=-15.62 |

## Unmapped inputs

- **CzdJSde0**: in_37 'Calculate Strategy on every History Tick'
- **G6KZH6HX**: in_41 'Calculate Strategy on every History Tick'
- **LcA4mcE6**: in_47 'Calculate Strategy on every History Tick'
- **NvKkkxJk**: in_37 'Calculate Strategy on every History Tick'
- **OmrCq7H3**: in_34 'Calculate Strategy on every History Tick'
- **VcRiudNf**: in_37 'Calculate Strategy on every History Tick'
- **Z9O5w3SG**: in_40 'Calculate Strategy on every History Tick'; first_visible_bar_time 'chart.left_visible_bar_time'; last_visible_bar_time 'chart.right_visible_bar_time'
- **asmZOvXE**: in_39 'Calculate Strategy on every History Tick'
- **b4HV7iJR**: in_28 'Calculate Strategy on every History Tick'
- **d1JxXpid**: in_45 'Calculate Strategy on every History Tick'
- **egTb7TgJ**: in_47 'Calculate Strategy on every History Tick'
- **hVnRPlWE**: in_78 'Calculate Strategy on every History Tick'
- **kzNfzrTV**: in_19 'Fear & Greed Source → MUST select the 0–100 series' (value '4dqCuw$15')
- **mpjNqADq**: in_60 'Calculate Strategy on every History Tick'
- **oc2K8Hkq**: in_11 'A #1' (value 'sX6t0P$1'); in_16 'A #2' (value 'z3f2Fn$4'); in_17 'B #2' (value 'z3f2Fn$2'); in_27 'A #1' (value 'sX6t0P$0'); in_32 'A #2' (value 'z3f2Fn$8'); in_33 'B #2' (value 'z3f2Fn$6')
- **sN5HznKE**: in_0 'Volume Threshold (x Average)'; in_1 'Lookback Period'; in_2 'Minimum Volume Filter (0 = disabled)'; in_3 'Impact Decay Factor'; in_4 'Impact Normalization Divisor'; in_5 'Consider Price Movement Size'; in_6 'Allow Extreme Values Beyond Bands'; in_7 'Detect Potential Exhaustion Points'; in_8 'Minimum Bars in Same Direction'; in_9 'Max Price Movement % for Exhaustion'; in_10 'Exhaustion Label Size'; in_11 'Highlight Exhaustion with Background'; in_12 'Generate Exhaustion Signals'; in_13 'Generate Breakout Signals on Exhaustion Failure'; in_14 'Exhaustion Position Size'; in_15 'Breakout Position Size'; in_16 'Show Exhaustion Text'; in_17 'Exhaustion Text Size'; in_18 'Bullish Exhaustion Text Color'; in_19 'Bearish Exhaustion Text Color'; in_20 'Consolidate Exhaustion Labels'; in_21 'Show Standard Deviation Bands'; in_22 'Bands Period'; in_23 'Bands Deviation Multiplier'; in_28 'Equilibrium Color (= 0)'; in_29 'Mild Bearish Color (-0.1 to 0)'; in_30 'Strong Bearish Color (-0.5 to -0.1)'; in_31 'Extreme Bearish Color (< -0.5)'; in_32 'Bullish Exhaustion Color'; in_33 'Bearish Exhaustion Color'; in_34 'Show Block Trade Labels'; in_35 'Color Chart Bars'; in_36 'Show Impact Line'; in_37 'Line Width'; in_38 'Impact Plot Style'; in_39 'Show Information Legend'; in_40 'Enable Trading Strategy'; in_41 'Signal Threshold'; in_42 'Use Trend Protection'; in_43 'Bullish Trend Protection'; in_44 'Bearish Trend Protection'; in_45 'Use Trailing Stop'; in_46 'Trailing Stop Loss (%)'; in_47 'Show Stop Loss Levels'
- **wVNfdkHu**: in_72 'Calculate Strategy on every History Tick'
- **wgsvzsT3**: in_30 'Calculate Strategy on every History Tick'
- **xx3enmiW**: in_55 'Calculate Strategy on every History Tick'

## Before / after (batch 4 only)

| run | transpiled | run ok | TV trades (run ok) | signal % | time % | full % | near % | 100 % | near >= 98 % | signal >= 90 % |
|---|---|---|---|---|---|---|---|---|---|---|
| first run (5fb7b19) | 46 | 46 | 10532 | 85.6 | 75.7 | 38.6 | 48.0 | 17 | 21 | 34 |
| batch-4 report (efe6a8e) | 47 | 47 | 10731 | 95.1 | 94.8 | 50.8 | 65.6 | 19 | 25 | 38 |
| engine round 2 (9671797) | 47 | 47 | 10731 | 95.1 | 94.8 | 52.6 | 67.3 | 19 | 25 | 38 |

Fixes (each with a regression test; the aligned 126 set never lost > 1 pt on any strategy):
- lexer: U+00A0 counts as whitespace; chart.left/right_visible_bar_time = first/last bar time.
- broker: the low/high -> close leg runs before the close execution (RwdDiWV5 46.6 -> 93.7, ybr8iE0K 7.2 -> 94.3).
- broker: a trailing exit with a 0-tick offset fills at the activation level (rXKcOXbw 28.9 -> 100).
- engine: barstate.islastconfirmedhistory = bar before the forming bar on 24x7 feeds (OmrCq7H3 0 -> 100).
- broker (9671797): a trailing exit issued while the trade is open, with its activation level already passed at the issuing close, is live from that close (not under calc_on_order_fills); re-issuing it with a moved trail_price restarts the trail (wZaUyI1j 0.1 -> 7.9, RwdDiWV5 93.7 -> 99.2, ybr8iE0K 94.3 -> 98.5).
- data: aVzNdTMg is COINBASE:ETHUSD (entry prices = Coinbase opens).

Quantity-drift check (TV's own equity from its trade list, our bar closes, our sizing formula
qty = floor(pct x equity / (close x (1 + commission %)))): wZaUyI1j 1336/1348, lGXPh60w 523/523,
aVzNdTMg 1306/1346, gIm9xHJ1 632/632 trades sized exactly as TV. Their remaining "qty" mismatches
are equity cascades from earlier price/time differences, not a sizing rule.

Rejected (evidence against):
- the "already active at the issuing close" trail rule for exits issued before the entry fills or
  under calc_on_order_fills: aligned A8gB4ha7 90.7 -> 2.3, 6hnGTVTM 80.3 -> 72.5, ATF5bdhc 92.8 -> 78.4.
- FIFO: a strategy.close() replaced by a later close() on the same bar still retires its own id's
  ledger: ABkXz6BY time 15.0 -> 1.5, 9pHwOZsM 83.6 -> 12.4, 3VLM19TH 93.3 -> 71.7.
