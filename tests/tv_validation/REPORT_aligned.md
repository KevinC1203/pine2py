# pine2py vs TradingView: aligned dataset (v2)

Generated 2026-11-21 15:41 (Asia/Taipei) by `tools/tv_validate.py --aligned`. 126 Binance/Coinbase strategies whose trades, inputs and Strategy properties come from the same report snapshot; every input is set to its report value and every property to the snapshot value. *Before* = the same strategies run with source defaults and the old export columns (tests/tv_validation/results).  Match definitions as in REPORT.md.

| run | strategies | run ok | TV trades | full % | near % | time % | 100 % | near >= 98 % |
|---|---|---|---|---|---|---|---|---|
| before (unaligned) | 126 | 121 | 29636 | 32.2 | 36.0 | 56.5 | 23 | 40 |
| after (aligned) | 126 | 121 | 29636 | 57.3 | 66.3 | 80.2 | 30 | 53 |

Status counts: ok=121, runtime-error=4, no-data=1

## Per strategy (before -> after)

| id | batch | symbol tf | status | TV | ours | full | near | time | unmapped inputs | first divergence / error |
|---|---|---|---|---|---|---|---|---|---|---|
| 03HpjkVN | a3 | BINANCE:PEOPLEUSDT.P 4H | ok | 321 | 321 | 0.0 -> 100.0 | 0.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 0rGWkv97 | a2 | COINBASE:BTCUSD 1W | ok | 4 | 4 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 0wggzSk5 | a3 | BINANCE:JUPUSDT 4H | ok | 83 | 84 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 0zeltpVg | a3 | BINANCE:JUPUSDT 30m | ok | 156 | 156 | 0.0 -> 100.0 | 0.0 -> 100.0 | 34.0 -> 100.0 | 0 |  |
| 2dvhxn9p | a2 | BINANCE:BTCUSDT.P 15m | ok | 186 | 186 | 0.0 -> 100.0 | 0.5 -> 100.0 | 5.4 -> 100.0 | 0 |  |
| 30vzSmVl | a2 | BINANCE:BTCUSDT 15m | ok | 9 | 9 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 3MZTtLkO | a2 | BINANCE:BTCUSDT 1D | ok | 76 | 76 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 3dJVvauo | a2 | BINANCE:BTCUSDT 1m | ok | 710 | 710 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 4DkeA0yv | a3 | BINANCE:LINKUSDT.P 1H | ok | 154 | 154 | 98.1 -> 100.0 | 98.1 -> 100.0 | 98.1 -> 100.0 | 0 |  |
| 4N7k2rJQ | a2 | BINANCE:BTCUSDT 1D | ok | 22 | 22 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 4u46vHxV | a3 | BINANCE:AXSUSDT.P 1H | ok | 312 | 312 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 4wG41fcR | a2 | COINBASE:BTCUSD 1H | ok | 98 | 98 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 5uh1u4MY | a3 | BINANCE:ETHUSDT.P 5m | ok | 15 | 15 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 6U7ZlXOV | a3 | BINANCE:BTCUSDT 1D | ok | 118 | 118 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 71yKm18B | a3 | BINANCE:SOLUSDT 4H | ok | 27 | 27 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 1 |  |
| 82iqzAE8 | a3 | BINANCE:FARTCOINUSDT.P 5m | ok | 87 | 87 | 0.0 -> 100.0 | 0.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 8I2576zL | a3 | BINANCE:ONEUSDT 1H | ok | 54 | 54 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| 9PFTZMHy | a3 | BINANCE:BTCUSDT 1H | ok | 159 | 159 | 0.0 -> 100.0 | 0.0 -> 100.0 | 0.0 -> 100.0 | 0 |  |
| ADx8qrBK | a3 | BINANCE:SOLUSDT 1H | ok | 29 | 29 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| Ab8n9Rx5 | a3 | COINBASE:LTCUSD 4H | ok | 11 | 11 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| AjvYpg19 | a3 | BINANCE:1000PEPEUSDT.P 15m | ok | 537 | 537 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| EkJU4wdn | a3 | COINBASE:BTCUSD 1D | ok | 25 | 25 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| RILPVD21 | a3 | COINBASE:BTCUSD 1H | ok | 129 | 129 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| VLRj2sG9 | a1 | BINANCE:BTCUSDT.P 1D | ok | 7 | 7 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| a6BZNE1n | a1 | BINANCE:HYPEUSDT.P 1H | ok | 499 | 499 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 1 |  |
| bWCnYln2 | a1 | COINBASE:ETHUSD 1H | ok | 77 | 77 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 1 |  |
| d117dN6D | a3 | COINBASE:BTCUSD 1H | ok | 79 | 79 | 24.1 -> 100.0 | 24.1 -> 100.0 | 26.6 -> 100.0 | 0 |  |
| fB8YZHDd | a1 | BINANCE:BTCUSDT 4H | ok | 76 | 76 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 1 |  |
| glkDiVaQ | a3 | COINBASE:ETHUSD 5m | ok | 251 | 251 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| i90KnZdf | a3 | COINBASE:ETHUSD 4H | ok | 93 | 93 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| jGEtP6Jg | a3 | COINBASE:ETHUSD 4H | ok | 46 | 46 | 100.0 -> 100.0 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 |  |
| b6zu2RjR | a3 | COINBASE:ETHUSDC 1H | ok | 589 | 589 | 99.7 -> 99.7 | 99.7 -> 99.7 | 100.0 -> 100.0 | 0 | #334: TV S 2024-06-09 14:00 3687.66 [Sell Signal Triggered] -> 2024-06-10 09:00 3669.08 [Buy Signal Triggered] q=1.0 pnl=18.58 / ours S 2024-06-09 14:00 3687.66 [Sell Signal Triggered] -> 2024-06-10 09:00 3669.75 [Buy Si |
| NoxpUsDz | a3 | COINBASE:ETHUSD 10m | ok | 312 | 313 | 99.4 -> 99.4 | 99.4 -> 99.4 | 99.7 -> 99.7 | 0 | #294: TV L 2025-03-26 05:50 2061.13 [Long] -> 2025-03-26 13:00 2059.05 [Long TP/SL] q=0.4851 pnl=-1.4087478635999648 / ours L 2025-03-26 05:50 2061.13 [Long] -> 2025-03-26 13:00 2064.68 [Close entry(s) order Long] q=0.48 |
| 5GmLg5FG | a3 | BINANCE:ETHUSDT 1m | ok | 299 | 299 | 99.3 -> 99.3 | 99.3 -> 99.3 | 99.3 -> 99.3 | 0 | #297: TV L 2025-08-04 11:47 3557.57 [GT Long] -> 2025-08-04 11:52 3558.84 [GT Short] q=1.0 pnl=1.27 / ours L 2025-08-04 11:47 3557.57 [GT Long] -> 2025-08-04 11:52 3558.84 [GT Short] q=1 pnl=1.27 |
| 7cMV8ocF | a3 | COINBASE:BTCUSD 1m | ok | 270 | 270 | 99.3 -> 99.3 | 99.3 -> 99.3 | 99.3 -> 99.3 | 0 | #61: TV L 2024-09-20 00:27 62879.67 [Shark-32 Long] -> 2024-09-20 01:30 62914.41 [Take Profit Long] q=1.0 pnl=34.74000000000524 / ours L 2024-09-20 00:27 62879.67 [Shark-32 Long] -> 2024-09-20 01:32 62952.19 [Take Profit |
| 7hTZJcdY | a3 | BINANCE:BTCUSDT 4H | ok | 825 | 826 | 98.9 -> 98.9 | 98.9 -> 98.9 | 100.0 -> 100.0 | 0 | #41: TV L 2017-12-06 04:00 12276.96 [Long] -> 2017-12-06 12:00 12328.84 [Exit Long] q=1.0 pnl=51.8799999999992 / ours L 2017-12-06 04:00 12249.97 [Long] -> 2017-12-06 12:00 12342.08 [Exit Long] q=1 pnl=92.11 |
| 2CFPtrWZ | a2 | BINANCE:BTCUSDT 15m | ok | 157 | 157 | 98.7 -> 98.7 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 | #127: TV S 2025-01-20 17:45 100789.0 [Short Entry] -> 2025-01-20 17:45 104618.85 [Margin call] q=0.2416 pnl=-926.2842907312014 / ours S 2025-01-20 17:45 100789.0 [Short Entry] -> 2025-01-20 17:45 104618.85 [Margin call]  |
| 82LZ3x0m | a3 | BINANCE:BTCUSDT 4H | ok | 381 | 381 | 98.7 -> 98.7 | 98.7 -> 98.7 | 99.5 -> 99.5 | 0 | #2: TV L 2017-09-07 16:00 4755.0 [My Long Entry Id] -> 2017-09-10 04:00 4144.0 [My Short Entry Id] q=1.0 pnl=-611.0 / ours L 2017-09-07 16:00 4755.0 [My Long Entry Id] -> 2017-09-08 20:00 4195.87 [My Short Entry Id] q=1  |
| DsnkjkXI | a3 | COINBASE:ETHUSD 1D | ok | 75 | 75 | 70.7 -> 98.7 | 70.7 -> 98.7 | 70.7 -> 100.0 | 0 | #7: TV S 2018-04-11 00:00 430.8 [Short Entry] -> 2018-04-13 00:00 495.23 [Short Exit] q=1.0 pnl=-65.35603 / ours S 2018-04-11 00:00 430.8 [Short Entry] -> 2018-04-13 00:00 495.77 [Short Exit] q=1 pnl=-65.8966 |
| J5akHbOr | a3 | COINBASE:XRPUSD 1H | ok | 43 | 43 | 97.7 -> 97.7 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 | #2: TV L 2024-02-03 01:00 0.5074 [XRP Long] -> 2024-03-02 02:00 0.6343 [XRP Long Exit] q=1.0 pnl=0.1257583 / ours L 2024-02-03 01:00 0.5073 [XRP Long] -> 2024-03-02 02:00 0.6342 [XRP Long Exit] q=1 pnl=0.125759 |
| On7JaUut | a3 | COINBASE:ETHUSD 2H | ok | 193 | 193 | 1.0 -> 97.4 | 1.0 -> 100.0 | 44.0 -> 100.0 | 1 | #116: TV S 2025-07-04 08:00 2535.92 [Short] -> 2025-07-06 12:00 2532.2 [Short Exit] q=6.1503 pnl=16.645025 / ours S 2025-07-04 08:00 2535.92 [Short] -> 2025-07-06 12:00 2532.21 [Short Exit] q=6.1503 pnl=16.5835 |
| 7WpyJVvp | a3 | COINBASE:BTCUSD 5m | ok | 32 | 31 | 3.1 -> 96.9 | 3.1 -> 96.9 | 3.1 -> 96.9 | 0 | #2: TV L 2025-09-04 02:20 111815.38 [Buy] -> 2025-09-04 02:30 111463.26 [Close entry(s) order Buy] q=0.044716 pnl=-16.144764 / ours S 2025-09-04 11:40 110965.26 [Sell] -> 2025-09-04 14:10 109795.04 [Close entry(s) order  |
| jSNZ1CmV | a3 | COINBASE:ETHUSD 1H | ok | 82 | 82 | 96.3 -> 96.3 | 98.8 -> 98.8 | 100.0 -> 100.0 | 1 | #15: TV L 2025-05-01 11:00 1847.79 [Long] -> 2025-05-02 16:00 1870.75 [Long Exit] q=137.0 pnl=2890.8 / ours L 2025-05-01 11:00 1847.79 [Long] -> 2025-05-02 16:00 1870.8 [Long Exit] q=137 pnl=2897.65 |
| 0GhXXwWS | a3 | BINANCE:DOGEUSDT 2H | ok | 293 | 293 | 3.1 -> 95.9 | 3.4 -> 100.0 | 6.1 -> 100.0 | 1 | #41: TV L 2022-06-13 06:00 0.05821 [DCA_4] -> 2022-06-16 00:00 0.06285 [Take Profit Hit] q=506.25 pnl=2.349 / ours L 2022-06-13 06:00 0.05821 [DCA_4] -> 2022-06-16 00:00 0.06285 [Take Profit Hit] q=506.2 pnl=2.34877 |
| 3Uel153a | a3 | BINANCE:SOLUSDT 5m | ok | 23 | 23 | 0.0 -> 95.7 | 73.9 -> 95.7 | 95.7 -> 100.0 | 0 | #6: TV L 2025-11-17 17:10 135.62 [LONG] -> 2025-11-18 05:15 135.87 [Close entry(s) order LONG] q=0.222 pnl=0.019337531 / ours L 2025-11-17 17:10 135.62 [LONG] -> 2025-11-18 05:15 135.87 [Close entry(s) order LONG] q=0.22 |
| jPrnA45h | a1 | COINBASE:ETHUSD 15m | ok | 133 | 132 | 95.5 -> 95.5 | 98.5 -> 98.5 | 99.2 -> 99.2 | 1 | #24: TV S 2026-05-08 20:45 2308.04 [Short] -> 2026-05-08 21:45 2314.63 [Short exit] q=0.434 pnl=-2.86006 / ours S 2026-05-08 20:45 2308.04 [Short] -> 2026-05-08 21:45 2314.62 [Short exit] q=0.434 pnl=-2.85572 |
| aZu9nEeK | a3 | COINBASE:BTCUSD 4H | ok | 764 | 769 | 0.0 -> 95.0 | 0.0 -> 95.0 | 44.0 -> 98.7 | 0 | #77: TV L 2025-01-06 19:16 102047.36 [Long] -> 2025-01-06 19:25 101920.35 [Short] q=1.0 pnl=-127.00999999999476 / ours L 2025-01-06 19:16 102047.36 [Long] -> 2025-01-06 19:25 101910.19 [Final Exit Long] q=1 pnl=-137.17 |
| JBkhGG04 | a3 | COINBASE:ETHUSD 4H | ok | 224 | 224 | 94.6 -> 94.6 | 96.4 -> 96.4 | 98.7 -> 98.7 | 0 | #3: TV L 2017-01-09 20:00 10.46 [Long] -> 2017-01-11 16:00 9.91 [Osc+MA Exit Long] q=9.5238 pnl=-5.276889961200006 / ours L 2017-01-09 20:00 10.46 [Long] -> 2017-01-11 16:00 9.92 [Osc+MA Exit Long] q=9.5238 pnl=-5.18167 |
| O6JixDqE | a3 | COINBASE:BTCUSD 1D | ok | 215 | 206 | 94.0 -> 94.0 | 94.9 -> 94.9 | 95.8 -> 95.8 | 0 | #0: TV S 2014-12-12 00:00 378.99 [Abnormal Negative Day] -> 2015-02-13 00:00 223.21 [Abnormal Positive Day] q=2.773925 pnl=432.11648865000006 / ours L 2015-07-25 00:00 289.13 [Abnormal Positive Day] -> 2015-07-30 00:00 2 |
| 4b2zWsyX | a3 | BINANCE:AXSUSDT.P 4H | ok | 156 | 156 | 92.9 -> 92.9 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 | #4: TV L 2021-02-09 12:00 1.343 [Trap Long] -> 2021-02-11 04:00 1.433 [Long Exit] q=743.963 pnl=65.92405 / ours L 2021-02-09 12:00 1.343 [Trap Long] -> 2021-02-11 04:00 1.433 [Long Exit] q=743.932 pnl=65.9213 |
| ATF5bdhc | a3 | BINANCE:ESPORTSUSDT.P 3m | ok | 4731 | 4691 | 0.8 -> 92.9 | 1.0 -> 93.3 | 1.4 -> 94.1 | 1 | #88: TV L 2026-06-08 10:48 0.06504 [Long Entry] -> 2026-06-08 10:48 0.06591 [TS Active] q=153.751 pnl=0.12369652 / ours L 2026-06-08 10:36 0.06461 [Long Entry] -> 2026-06-08 10:36 0.0649 [TS Active] q=154.726 pnl=0.03485 |
| A8gB4ha7 | a3 | BINANCE:LTCUSD.P 4H | ok | 43 | 42 | 90.7 -> 90.7 | 90.7 -> 90.7 | 93.0 -> 93.0 | 0 | #2: TV S 2021-05-22 04:00 178.87 [Short Five] -> 2021-05-22 04:00 161.69 [exit_sell] q=0.55 pnl=9.449 / ours S 2021-05-22 20:00 169.24 [Short Five] -> 2021-05-22 20:00 176.13 [Margin call] q=0.12 pnl=-0.8268 |
| pWT8wmAC | a1 | BINANCE:SOLUSDT 1H | ok | 272 | 265 | 89.0 -> 89.0 | 90.8 -> 90.8 | 97.4 -> 97.4 | 0 | #126: TV S 2025-11-17 16:00 137.14 [UT ▼] -> 2025-11-18 09:00 137.79 [UT ✕] q=21.103 pnl=-16.60232 / ours S 2025-11-17 16:00 137.14 [UT ▼] -> 2025-11-18 09:00 137.79 [UT ✕] q=21.104 pnl=-16.6025 |
| Z8EhgIzs | a3 | COINBASE:ETHUSD 1D | ok | 178 | 178 | 87.1 -> 87.1 | 98.3 -> 98.3 | 100.0 -> 100.0 | 1 | #18: TV S 2017-10-24 00:00 285.81 [Short] -> 2017-11-14 00:00 333.93 [SL] q=1.2144 pnl=-58.813232 / ours S 2017-10-24 00:00 285.83 [Short] -> 2017-11-14 00:00 333.93 [SL] q=1.2144 pnl=-58.789 |
| BAtVOXqQ | a3 | COINBASE:SUIUSD 1W | ok | 7 | 7 | 0.0 -> 85.7 | 0.0 -> 85.7 | 0.0 -> 100.0 | 0 | #1: TV L 2024-03-25 00:00 1.9127 [Long] -> 2024-04-08 00:00 1.5681 [Long Stop] q=52.29 pnl=-18.474161 / ours L 2024-03-25 00:00 1.9147 [Long] -> 2024-04-08 00:00 1.5697 [Long Stop] q=52.235 pnl=-18.4761 |
| CQU0ksVC | a1 | BINANCE:ONDOUSDT.P 3m | ok | 146 | 146 | 85.6 -> 85.6 | 97.9 -> 97.9 | 100.0 -> 100.0 | 1 | #22: TV S 2026-10-29 15:09 0.4257 [ENTRY_MAKER] -> 2026-10-29 16:06 0.4355 [Margin call] q=3198.872 pnl=-31.624432 / ours S 2026-10-29 15:09 0.4257 [ENTRY_MAKER] -> 2026-10-29 16:06 0.4355 [Margin call] q=3198.868 pnl=-3 |
| 6hnGTVTM | a3 | BINANCE:LTCUSD.P 3H | ok | 436 | 438 | 80.3 -> 80.3 | 80.5 -> 80.5 | 99.3 -> 99.3 | 0 | #281: TV S 2024-02-10 06:00 70.65 [Short Five] -> 2024-02-13 12:00 69.33 [exit_sell] q=1.41 pnl=1.6243539 / ours S 2024-02-10 06:00 70.65 [Short Five] -> 2024-02-13 12:00 69.21 [exit_sell] q=1.41 pnl=1.79376 |
| 8qSr57Sx | a3 | COINBASE:PUMPUSD 1D | ok | 5 | 5 | 0.0 -> 80.0 | 0.0 -> 80.0 | 0.0 -> 100.0 | 0 | #0: TV L 2025-08-04 00:00 0.002922 [LONG] -> 2025-08-11 00:00 0.00311 [Close entry(s) order LONG] q=34246.575 pnl=5.921918 / ours L 2025-08-04 00:00 0.002922 [LONG] -> 2025-08-11 00:00 0.00311 [Close entry(s) order LONG] |
| BjLwxoH4 | a3 | COINBASE:SOLUSDC.P 1H | ok | 577 | 577 | 78.3 -> 78.3 | 88.0 -> 88.0 | 99.8 -> 99.8 | 0 | #3: TV S 2023-11-29 21:00 59.416 [Short] -> 2023-12-05 08:00 59.692 [Close entry(s) order Short] q=253.062 pnl=-77.38054 / ours S 2023-11-29 21:00 59.412 [Short] -> 2023-12-05 08:00 59.692 [Close entry(s) order Short] q= |
| 0rVYn2c4 | a3 | BINANCE:ETHUSDT.P 1H | ok | 547 | 547 | 0.0 -> 77.5 | 6.8 -> 99.8 | 79.2 -> 100.0 | 0 | #173: TV L 2024-01-08 16:00 2269.94 [LONG] -> 2024-01-09 13:00 2264.28 [Close entry(s) order LONG] q=7.9875 pnl=-45.20925 / ours L 2024-01-08 16:00 2269.94 [LONG] -> 2024-01-09 13:00 2264.21 [Close entry(s) order LONG] q |
| W67tJltC | a3 | COINBASE:ETHUSD 1D | ok | 152 | 152 | 0.0 -> 77.0 | 0.0 -> 91.4 | 97.4 -> 97.4 | 1 | #2: TV L 2016-12-19 00:00 7.65 [Long] -> 2016-12-20 00:00 7.63 [Short] q=919.01 pnl=-25.401436 / ours L 2016-12-19 00:00 7.65 [Long] -> 2016-12-20 00:00 7.63 [Short] q=918.9756 pnl=-25.4005 |
| 9qFCuXqF | a3 | BINANCE:ETHUSDT 4H | ok | 281 | 281 | 72.6 -> 72.6 | 97.5 -> 97.5 | 100.0 -> 100.0 | 0 | #2: TV S 2017-09-14 12:00 238.38 [Sell] -> 2017-09-18 04:00 282.05 [Close entry(s) order Sell] q=0.4187 pnl=-18.502533041000003 / ours S 2017-09-14 12:00 238.38 [Sell] -> 2017-09-18 04:00 283.05 [Close entry(s) order Sel |
| 9MJHJreu | a3 | BINANCE:SOLUSDT 1H | ok | 133 | 131 | 69.9 -> 69.9 | 69.9 -> 69.9 | 69.9 -> 69.9 | 0 | #0: TV L 2022-03-02 04:00 104.25 [Long] -> 2022-03-03 01:00 100.15 [Close entry(s) order Long] q=0.959 pnl=-3.931899999999995 / ours L 2022-03-02 15:00 104.31 [Long] -> 2022-03-03 01:00 100.15 [Close entry(s) order Long] |
| yTiTmBLU | a1 | COINBASE:ETHUSD 1D | ok | 128 | 128 | 68.8 -> 68.8 | 99.2 -> 99.2 | 100.0 -> 100.0 | 1 | #13: TV L 2017-11-19 00:00 346.62 [Long] -> 2017-11-24 00:00 446.42 [Exit L] q=2.9187 pnl=290.12894 / ours L 2017-11-19 00:00 346.62 [Long] -> 2017-11-24 00:00 446.43 [Exit L] q=2.9187 pnl=290.158 |
| KHBR2H0R | a3 | COINBASE:BTCUSD 8H | ok | 260 | 249 | 0.0 -> 64.6 | 0.0 -> 92.7 | 0.0 -> 94.2 | 1 | #0: TV L 2015-02-13 08:00 241.14 [tL] -> 2015-03-18 08:00 274.34 [xuS] q=20.734842 pnl=683.05255 / ours L 2015-08-07 08:00 280.99 [sfpL] -> 2015-08-08 08:00 269.28 [smrtstp] q=17.795494 pnl=-213.281 |
| 3VLM19TH | a3 | BINANCE:XRPUSDT 15m | ok | 269 | 269 | 63.9 -> 63.9 | 63.9 -> 63.9 | 93.3 -> 93.3 | 0 | #172: TV L 2026-03-17 05:30 1.5145 [Grid_BUY_L1] -> 2026-03-24 22:00 1.4138 [Grid_TP_L7] q=105.0 pnl=-10.757983 / ours L 2026-03-17 05:30 1.5145 [Grid_BUY_L1] -> 2026-03-24 22:00 1.4138 [Grid_TP_L7] q=285 pnl=-29.2002 |
| A48GRBwD | a3 | BINANCE:VIRTUALUSDT.P 15m | ok | 26 | 26 | 0.0 -> 50.0 | 0.0 -> 92.3 | 19.2 -> 100.0 | 0 | #9: TV L 2025-02-23 22:45 1.1628 [Long] -> 2025-02-23 23:00 1.1628 [Exit Long] q=2524.0 pnl=-2.9349072 / ours L 2025-02-23 22:45 1.1628 [Long] -> 2025-02-23 23:00 1.1627 [Exit Long] q=2524 pnl=-3.18718 |
| JqHBw7D3 | a3 | COINBASE:SOLUSD 4H | ok | 29 | 29 | 48.3 -> 48.3 | 100.0 -> 100.0 | 100.0 -> 100.0 | 0 | #14: TV L 2023-09-29 04:00 20.2 [Long] -> 2024-01-08 00:00 89.49 [Close entry(s) order Long] q=205.784 pnl=14236.201 / ours L 2023-09-29 04:00 20.2 [Long] -> 2024-01-08 00:00 89.49 [Close entry(s) order Long] q=205.682 p |
| IWsVZZLF | a1 | COINBASE:ETHUSD 30m | ok | 157 | 158 | 47.1 -> 47.1 | 84.7 -> 84.7 | 99.4 -> 99.4 | 1 | #1: TV S 2026-01-11 12:00 3101.24 [S-REV] -> 2026-01-11 12:00 3100.62 [Margin call] q=0.0004 pnl=-0.000992372 / ours S 2026-01-11 12:00 3101.24 [S-REV] -> 2026-01-11 12:00 3106.88 [Margin call] q=0.4636 pnl=-4.05375 |
| 7T0JUDc6 | a3 | BINANCE:XAUUSDT.P 1H | ok | 7 | 7 | 42.9 -> 42.9 | 42.9 -> 42.9 | 42.9 -> 42.9 | 0 | #0: TV L 2026-02-13 16:00 5007.64 [Long] -> 2026-02-13 17:00 5019.8 [Long Exit] q=1.0 pnl=12.16 / ours L 2026-02-13 16:00 5007.64 [Long] -> 2026-02-14 07:00 5037.29 [Long Exit] q=1 pnl=29.65 |
| GoeqO1ev | a3 | COINBASE:ETHUSD 2H | ok | 199 | 199 | 0.0 -> 32.2 | 0.0 -> 98.5 | 0.0 -> 100.0 | 1 | #63: TV L 2024-12-09 22:00 3699.55 [Long] -> 2024-12-18 20:00 3714.28 [Long Exit] q=0.2784 pnl=3.2752278 / ours L 2024-12-09 22:00 3699.55 [Long] -> 2024-12-18 20:00 3700.4 [Long Exit] q=0.2794 pnl=-0.589528 |
| 9pHwOZsM | a3 | BINANCE:BNBUSDT 15m | ok | 330 | 330 | 29.7 -> 29.7 | 29.7 -> 29.7 | 83.6 -> 83.6 | 0 | #20: TV L 2026-02-10 18:45 615.88 [Grid_BUY_L8] -> 2026-02-11 18:45 610.02 [Grid_TP_L10] q=0.254 pnl=-1.6752672 / ours L 2026-02-10 18:45 615.88 [Grid_BUY_L8] -> 2026-02-11 18:45 610.02 [Grid_TP_L10] q=0.954 pnl=-6.29215 |
| 69ZFfJ5L | a3 | BINANCE:BTCUSDT 4H | ok | 268 | 270 | 26.9 -> 27.6 | 27.2 -> 28.0 | 27.2 -> 28.7 | 1 | #1: TV L 2017-10-20 20:00 6010.06 [XGB-Mini] -> 2017-10-21 12:00 6149.94 [XGB Exit] q=0.08319 pnl=11.628298 / ours L 2017-10-19 00:00 5585.05 [XGB-Mini] -> 2017-10-20 04:00 5639.9 [XGB Exit] q=0.08952 pnl=4.90122 |
| 3fea8k4Z | a2 | BINANCE:BTCUSDT 2H | ok | 104 | 19 | 0.0 -> 18.3 | 0.0 -> 18.3 | 4.8 -> 18.3 | 0 | #19: TV L 2023-01-08 22:00 16957.33 [entry1] -> 2023-01-11 14:00 17332.38 [Close entry(s) order entry1] q=0.59734 pnl=203.54975162859955 / ours None |
| 6I0p6rPM | a3 | BINANCE:ZECUSDT.P 1m | ok | 115 | 72 | 13.9 -> 18.3 | 13.9 -> 18.3 | 19.1 -> 25.2 | 0 | #0: TV L 2025-11-24 00:10 567.58 [RevBuy -1%] -> 2025-11-24 00:53 577.13 [RevTrail] q=0.0017 pnl=0.015748499 / ours S 2025-11-25 00:07 523.68 [RevSell 1%] -> 2025-11-25 02:27 514.23 [RevBuy -1%] q=0.0019 pnl=0.017462 |
| Zcf69Yqd | a3 | COINBASE:BTCEUR 1D | ok | 55 | 55 | 18.2 -> 18.2 | 76.4 -> 76.4 | 100.0 -> 100.0 | 0 | #10: TV S 2017-01-25 00:00 829.46 [Sell] -> 2017-02-10 00:00 928.35 [Buy] q=120.868592 pnl=-11952.695062879999 / ours S 2017-01-25 00:00 829.46 [Sell] -> 2017-02-10 00:00 928.0 [Buy] q=120.86859 pnl=-11910.4 |
| 8ltrS3Yg | a3 | BINANCE:LTCUSDT 2H | ok | 142 | 143 | 12.7 -> 12.7 | 12.7 -> 12.7 | 97.2 -> 97.2 | 0 | #18: TV S 2022-01-04 16:00 150.3 [Short] -> 2022-01-04 18:00 147.5 [Exit Short] q=37.33 pnl=104.524 / ours L 2022-01-31 00:00 108.5 [Long] -> 2022-01-31 00:00 107.0 [Exit Long] q=32.66 pnl=-49.0047 |
| 6TTej4aZ | a3 | COINBASE:ETHUSD 15m | ok | 114 | 114 | 12.3 -> 12.3 | 97.4 -> 97.4 | 100.0 -> 100.0 | 0 | #0: TV L 2024-03-03 23:30 3482.13 [Long] -> 2024-03-04 00:15 3515.61 [Take Profit/Stop Loss] q=10.0 pnl=50200.088000000025 / ours L 2024-03-03 23:30 3482.13 [Long] -> 2024-03-04 00:15 3515.61 [Take Profit/Stop Loss] q=10 |
| YdPN7mVe | a1 | COINBASE:ETHUSD 1D | ok | 121 | 121 | 9.9 -> 9.9 | 86.0 -> 86.0 | 95.0 -> 95.0 | 1 | #9: TV L 2017-01-03 00:00 9.61 [Long] -> 2017-02-14 00:00 12.5 [TP1] q=139.3515 pnl=401.1853 / ours L 2017-01-03 00:00 9.61 [Long] -> 2017-02-14 00:00 12.5 [TP1] q=139.3511 pnl=401.184 |
| AcsNIzBt | a3 | BINANCE:BTCUSDT 30m | ok | 383 | 383 | 8.9 -> 8.9 | 9.1 -> 9.1 | 99.7 -> 99.7 | 0 | #6: TV L 2023-01-16 04:00 21074.8 [Long] -> 2023-01-16 14:30 20867.3 [Close entry(s) order Long] q=0.09704 pnl=-24.2131231424152 / ours L 2023-01-16 04:00 21074.8 [Long] -> 2023-01-16 14:30 20867.3 [Close entry(s) order  |
| 3E33waKe | a3 | BINANCE:ETHUSDT 4H | ok | 103 | 105 | 7.8 -> 7.8 | 7.8 -> 7.8 | 88.3 -> 88.3 | 0 | #8: TV L 2023-03-06 08:00 1565.47 [entry1] -> 2023-03-07 16:00 1560.66 [Close position order] q=3.6815 pnl=-29.216862594999803 / ours L 2023-03-06 08:00 1565.47 [entry1] -> 2023-03-07 12:00 1554.39 [entry1] q=3.6815 pnl= |
| FDeprmix | a3 | COINBASE:ETHUSD 1D | ok | 106 | 108 | 6.6 -> 6.6 | 7.5 -> 7.5 | 100.0 -> 100.0 | 1 | #7: TV L 2017-02-14 00:00 13.17 [Long] -> 2017-02-26 00:00 14.79 [Long Exit] q=177.5007 pnl=285.06967 / ours L 2017-02-14 00:00 13.16 [Long] -> 2017-02-26 00:00 14.79 [Long Exit] q=177.6356 pnl=287.064 |
| PGMAHksx | a1 | COINBASE:ETHUSD 1D | ok | 173 | 173 | 5.8 -> 5.8 | 92.5 -> 92.5 | 100.0 -> 100.0 | 1 | #10: TV L 2017-01-21 00:00 10.67 [L] -> 2017-02-14 00:00 12.64 [XL] q=959.0699 pnl=1878.1897 / ours L 2017-01-21 00:00 10.67 [L] -> 2017-02-14 00:00 12.63 [XL] q=959.9712 pnl=1870.36 |
| 5fFW7vOH | a3 | BINANCE:SOLUSDT.P 1H | ok | 163 | 163 | 5.5 -> 5.5 | 99.4 -> 99.4 | 99.4 -> 99.4 | 0 | #9: TV L 2023-03-10 19:00 17.47 [Long] -> 2023-03-12 09:00 18.07 [Long Exit] q=156.966 pnl=91.39031 / ours L 2023-03-10 19:00 17.47 [Long] -> 2023-03-12 10:00 18.05 [Long Exit] q=156.966 pnl=88.2526 |
| gqaZYhUN | a3 | COINBASE:ETHUSD 2H | ok | 334 | 335 | 0.3 -> 4.8 | 1.5 -> 81.1 | 68.6 -> 100.0 | 1 | #16: TV L 2024-02-12 16:00 2558.78 [Long] -> 2024-02-12 18:00 2609.63 [Exit Long] q=29.8803 pnl=1442.1964 / ours L 2024-02-12 16:00 2558.78 [Long] -> 2024-02-12 18:00 2609.63 [Exit Long] q=29.7915 pnl=1437.91 |
| 2EEuy0st | a3 | BINANCE:AXSUSDT 3m | ok | 22 | 30 | 0.0 -> 4.5 | 0.0 -> 4.5 | 0.0 -> 90.9 | 2 | #1: TV S 2024-05-06 23:40 7.329 [ENTER_SHORT] -> 2024-05-08 00:30 7.166 [EXIT_SHORT_TP] q=34.323 pnl=5.221515086249979 / ours L 2024-05-06 21:30 7.444 [ENTER_LONG] -> 2024-05-07 00:20 7.304 [EXIT_LONG_SL] q=33.793 pnl=-5 |
| X0F9OE4L | a3 | COINBASE:ETHUSD 1D | ok | 166 | 166 | 4.2 -> 4.2 | 7.2 -> 7.2 | 99.4 -> 99.4 | 1 | #7: TV S 2016-11-12 00:00 10.28 [Short] -> 2016-11-18 00:00 9.91 [Fan compression] q=108.1188 pnl=38.9125 / ours S 2016-11-12 00:00 10.28 [Short] -> 2016-11-18 00:00 9.91 [Fan compression] q=108.0406 pnl=38.8844 |
| 7kbjZ4he | a3 | COINBASE:ETHUSD 4H | ok | 180 | 180 | 3.3 -> 3.3 | 97.8 -> 97.8 | 100.0 -> 100.0 | 0 | #6: TV L 2020-04-02 04:00 136.74 [Long] -> 2020-04-06 04:00 151.64 [TP/SL Long] q=738.8825 pnl=11009.349250000005 / ours L 2020-04-02 04:00 136.74 [Long] -> 2020-04-06 04:00 151.63 [TP/SL Long] q=738.8825 pnl=11002 |
| bKaDsgIz | a3 | COINBASE:ETHUSD 2H | ok | 235 | 235 | 0.9 -> 3.0 | 0.9 -> 96.6 | 68.9 -> 100.0 | 1 | #7: TV L 2024-02-12 16:00 2558.79 [long] -> 2024-02-13 14:00 2594.62 [Long Stop] q=12.1862 pnl=405.2313 / ours L 2024-02-12 16:00 2558.79 [long] -> 2024-02-13 14:00 2594.38 [Long Stop] q=12.0949 pnl=399.294 |
| 97S8QHLT | a3 | BINANCE:SOLUSDT.P 5m | ok | 350 | 331 | 0.0 -> 2.0 | 1.1 -> 32.6 | 41.7 -> 73.7 | 1 | #0: TV L 2026-04-20 05:20 84.03 [Long] -> 2026-04-20 05:20 83.95 [Long Exit] q=11.89 pnl=-2.9484823 / ours L 2026-04-20 05:20 84.02 [Long] -> 2026-04-20 05:20 83.95 [Long Exit] q=11.89 pnl=-2.82946 |
| ABkXz6BY | a3 | BINANCE:LINKUSDT 15m | ok | 1289 | 1292 | 1.2 -> 1.2 | 1.2 -> 1.2 | 15.0 -> 15.0 | 0 | #13: TV L 2026-02-11 09:30 8.253 [Grid_BUY_L33] -> 2026-02-11 18:45 8.317 [Grid_TP_L33] q=4.766 pnl=0.22605138 / ours L 2026-02-11 09:30 8.253 [Grid_BUY_L33] -> 2026-02-11 18:45 8.317 [Grid_TP_L33] q=33.595 pnl=1.59341 |
| ABYnIcdl | a3 | BINANCE:BTCUSDT.P 30m | ok | 113 | 6 | 0.0 -> 0.9 | 0.0 -> 1.8 | 0.0 -> 1.8 | 19 | #0: TV L 2023-08-31 12:00 27272.7 [OTE Long] -> 2023-08-31 12:00 27165.8 [Long OTE Loss] q=0.001832 pnl=-0.215787066399996 / ours L 2023-09-02 18:00 25801.0 [OTE Long] -> 2023-09-02 18:00 25754.5 [Long OTE Loss] q=0.0019 |
| EcEYc8ap | a3 | COINBASE:ETHUSD 1D | ok | 168 | 158 | 0.0 -> 0.6 | 0.6 -> 0.6 | 18.5 -> 87.5 | 1 | #1: TV S 2016-08-14 00:00 11.61 [Short] -> 2016-09-01 00:00 12.28 [Short Exit] q=2283.0911 pnl=-1529.671 / ours S 2016-08-14 00:00 11.61 [Short] -> 2016-09-20 00:00 13.72 [Short Exit] q=2283.0911 pnl=-4817.32 |
| 0BcdTWoV | a2 | COINBASE:BTCUSD 1D | ok | 56 | 0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 1 | #0: TV L 2015-04-03 00:00 254.79 [Long] -> 2015-04-09 00:00 246.81 [Close entry(s) order Long] q=10.0 pnl=-79.8 / ours None |
| 0moOi6G5 | a3 | BINANCE:ETHUSDT 1H | ok | 123 | 397 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 1 | #0: TV L 2017-09-05 16:00 4442.48 [#ENTRY] -> 2017-09-07 12:00 4755.0 [#TP] q=0.67529 pnl=206.69395 / ours L 2017-08-19 21:00 293.25 [#ENTRY] -> 2017-08-21 05:00 314.05 [#TP] q=10.23017 pnl=208.439 |
| 1BJZkv2N | a3 | BINANCE:RIVERUSDT.P 15m | ok | 199 | 328 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 1 | #0: TV S 2026-04-28 01:05 4689.42 [Short] -> 2026-04-28 01:30 4684.4 [Exit Short] q=2.1 pnl=10.542 / ours S 2026-04-27 15:10 6.51 [Short] -> 2026-04-27 15:15 6.44 [Exit Short] q=1531.3 pnl=107.191 |
| 1ZzK4sYH | a2 | BINANCE:BTCUSDT.P 5m | ok | 80 | 22777 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 18 | #0: TV L 2024-09-06 20:00 53534.27 [Long] -> 2024-09-06 21:00 52888.0 [SL%] q=9.3398 pnl=-6036.032546000039 / ours L 2024-09-01 00:05 58951.4 [Long] -> 2024-09-01 00:10 59004.6 [TP1] q=4.24078 pnl=225.609 |
| 2lReWXAY | a3 | BINANCE:FETUSD 1D | ok | 131 | 0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0 | #0: TV L 2019-04-12 00:00 0.18182255 [10000] -> 2019-04-18 00:00 0.2079728 [Sell] q=76307.0 pnl=1995.4456 / ours None |
| 2m81w52Q | a2 | BINANCE:BTCUSD 1D | ok | 246 | 86 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 1 | #0: TV S 2020-01-04 00:00 7327.6 [ChBrkSE] -> 2020-01-14 00:00 8278.03 [ChBrkLE] q=1.0 pnl=-950.43 / ours S 2020-02-27 00:00 8786.0 [SHORT] -> 2020-04-07 00:00 7329.9 [LONG] q=1 pnl=1456.1 |
| 3F1KQb6D | a2 | BINANCE:BTCUSDT 1H | runtime-error | 204 |  |  ->  |  ->  |  ->  | 1 | NotImplementedError: request.security(): no public data for 'CRYPTOCAP:TOTAL' : no public source for CRYPTOCAP:TOTAL @loader:221 |
| 4U5EsPrp | a2 | BINANCE:BTCUSD 1m | ok | 1878 | 2020 | 0.0 -> 0.0 | 0.0 -> 0.0 | 45.1 -> 45.1 | 0 | #0: TV S 2025-08-04 03:16 114752.56 [Short] -> 2025-08-04 03:44 114702.94 [Long] q=1.0 pnl=49.62 / ours S 2025-08-04 03:16 114685.93 [Short] -> 2025-08-04 03:42 114628.25 [Long] q=1 pnl=57.68 |
| 57G5qtkg | a3 | BINANCE:DOGEUSDT.P 2H | runtime-error | 401 |  |  ->  |  ->  |  ->  | 0 | NotImplementedError: request.security(): no public data for 'CRYPTOCAP:OTHERS.D' : no public source for CRYPTOCAP:OTHERS.D @loader:221 |
| 5f6Y0HS9 | a3 | BINANCE:TRXUSDT 1D | ok | 156 | 158 | 0.0 -> 0.0 | 0.0 -> 0.0 | 97.4 -> 97.4 | 0 | #0: TV L 2021-09-06 00:00 0.1 [Long] -> 2021-09-13 00:00 0.11 [Close position order] q=499.95 pnl=4.9890013 / ours L 2021-09-06 00:00 0.1052 [Long] -> 2021-09-13 00:00 0.11241 [Close position order] q=475.28 pnl=3.41643 |
| 6MsOzaoy | a3 | BINANCE:BTCUSDT 1H | ok | 72 | 108 | 0.0 -> 0.0 | 0.0 -> 0.0 | 66.7 -> 66.7 | 1 | #0: TV S 2024-02-13 03:00 49947.55 [SELL] -> 2024-02-13 14:00 48713.75 [TARGET] q=0.1001 pnl=118.565384 / ours L 2024-01-12 11:00 46063.64 [BUY] -> 2024-01-12 14:00 45779.0 [DELTA RECLAIM] q=0.10854 pnl=-35.8791 |
| 7nv3hTpO | a3 | BINANCE:BTCUSD 1D | ok | 29 | 30 | 0.0 -> 0.0 | 0.0 -> 0.0 | 89.7 -> 89.7 | 0 | #0: TV L 2020-04-09 00:00 7380.73 [Long] -> 2020-06-26 00:00 9290.19 [Close entry(s) order Long] q=27.097039 pnl=51288.98 / ours L 2020-04-09 00:00 7360.26 [Long] -> 2020-04-16 00:00 6621.25 [Close entry(s) order Long] q |
| 800ndgbX | a3 | BINANCE:XLMUSDT.P 5m | ok | 39 | 47 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 9 | #0: TV L 2024-10-21 02:00 0.09738 [Trade] -> 2024-10-21 07:10 0.09704 [Close Long] q=12837.0 pnl=-5.612464770000089 / ours L 2024-10-21 20:00 0.09614 [Buy] -> 2024-10-23 10:50 0.09421 [Exit Long] q=13000 pnl=-26.3273 |
| 8iyycJbD | a3 | BINANCE:ETHUSDT 2H | ok | 104 | 207 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0 | #0: TV L 2025-01-09 08:00 4.298 [Long] -> 2025-01-15 12:00 4.032 [Long TP1] q=0.5 pnl=-0.1350825 / ours L 2025-01-05 14:00 3629.6 [Long] -> 2025-01-07 14:00 3479.88 [Long TP1] q=0.5 pnl=-76.6374 |
| 9eAe3a0B | a3 | COINBASE:BONKUSD 4H | ok | 6 | 0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0 | #0: TV L 2025-03-12 13:00 1.08e-05 [Long] -> 2025-03-16 11:00 1.069e-05 [Exit Long] q=1.0 pnl=-1.0999999999999895e-07 / ours None |
| A5WfhJfe | a3 | COINBASE:AAVEUSD 12H | ok | 223 | 215 | 0.0 -> 0.0 | 0.0 -> 0.0 | 94.6 -> 94.6 | 0 | #0: TV L 2020-10-22 00:00 35.17 [Long] -> 2020-10-22 00:00 34.39 [Long Exit] q=28.412 pnl=-23.643614 / ours S 2021-01-03 00:00 85.87 [Short] -> 2021-01-03 12:00 87.72 [Short Exit] q=11.642 pnl=-23.0534 |
| AR2MUnwH | a3 | BINANCE:PAXGUSDT.P 15m | ok | 440 | 1067 | 0.0 -> 0.0 | 0.0 -> 0.0 | 29.1 -> 29.1 | 1 | #0: TV L 2026-06-07 23:42 4338.03 [Long] -> 2026-06-08 00:21 4350.59 [Exit] q=2.3 pnl=28.888 / ours L 2026-06-07 23:33 4327.22 [Long] -> 2026-06-08 00:18 4337.85 [Exit] q=2.3 pnl=24.449 |
| AbWGtK83 | a3 | COINBASE:ETHUSD 1m | ok | 192 | 203 | 0.0 -> 0.0 | 0.0 -> 0.0 | 14.6 -> 14.6 | 0 | #0: TV L 2024-06-17 01:32 3612.11 [Long] -> 2024-06-17 01:40 3606.75 [Take Profit/Stop Loss] q=1.0 pnl=-843.5900000000199 / ours L 2024-06-17 01:32 3612.58 [Long] -> 2024-06-17 01:44 3602.89 [Take Profit/Stop Loss] q=1 p |
| B0skL3uT | a3 | COINBASE:BTCUSD 1D | runtime-error | 40 |  |  ->  |  ->  |  ->  | 0 | NotImplementedError: request.security(): no public data for 'BITMEX:BVOL7D' : no public source for BITMEX:BVOL7D @loader:221 |
| B3Ey5I4g | a3 | BINANCE:BTCUSDT 15m | ok | 102 | 108 | 0.0 -> 0.0 | 0.0 -> 0.0 | 43.1 -> 78.4 | 0 | #0: TV S 2025-01-03 19:30 98691.03 [Short] -> 2025-01-03 20:00 98297.31 [Exit Short] q=3.039013 pnl=957.0601479166355 / ours S 2025-01-03 19:30 98697.84 [Short] -> 2025-01-03 20:00 98303.05 [Exit Short] q=3.038364 pnl=96 |
| EHnZGhY5 | a3 | COINBASE:BTCUSD 1D | ok | 27 | 19 | 0.0 -> 0.0 | 0.0 -> 0.0 | 3.7 -> 63.0 | 0 | #0: TV L 2015-01-24 00:00 215.0 [Long] -> 2015-01-24 00:00 215.0 [Short] q=13.72175 pnl=0.0 / ours L 2015-08-09 00:00 262.02 [Long] -> 2017-04-15 00:00 734.63 [Exit Long] q=76.005168 pnl=35920.8 |
| EbAcK7HY | a3 | COINBASE:BTCUSD 5m | ok | 72 | 0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0 | #0: TV L 2025-01-15 15:02 2680.68 [Fib 50%] -> 2025-01-15 20:32 2696.23 [Fib Exit] q=3.7 pnl=57.535 / ours None |
| Ejwf4uTG | a1 | COINBASE:SLRZ2026 15m | no-data | 50 |  |  ->  |  ->  |  ->  | 0 | no public source |
| LtxxDc94 | a3 | COINBASE:BTCUSD 1W | ok | 17 | 14 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 76.5 | 0 | #0: TV L 2015-07-13 00:00 312.22 [LONG] -> 2015-08-10 00:00 267.57 [Close entry(s) order LONG] q=3.195189 pnl=-147.29654 / ours S 2018-06-11 00:00 6770.28 [SHORT] -> 2018-11-26 00:00 3936.73 [Close entry(s) order SHORT]  |
| NEl8zZ7c | a1 | BINANCE:BNBUSDT 1D | runtime-error | 16 |  |  ->  |  ->  |  ->  | 1 | NotImplementedError: request.security() on a renko ticker (non-standard chart) is not supported @_security:343 |
| NMag7dki | a3 | COINBASE:BTCUSD 4H | ok | 150 | 9 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 28 | #0: TV L 2015-06-18 00:00 250.18 [Buy] -> 2015-06-18 00:00 250.24 [Bull Trail] q=1.0 pnl=0.060000000000002274 / ours S 2016-01-06 00:00 433.32 [Validated Bullish Exhaustion] -> 2016-01-07 00:00 430.66 [Close entry(s) ord |
| NkYyPLoS | a3 | COINBASE:BTCUSD 4H | ok | 423 | 427 | 0.0 -> 0.0 | 0.0 -> 5.4 | 68.1 -> 67.8 | 0 | #0: TV L 2016-02-10 20:00 378.46 [L_Entry] -> 2016-02-24 00:00 420.41 [S_Entry] q=264.240566 pnl=11083.203 / ours L 2016-02-10 20:00 378.46 [L_Entry] -> 2016-02-24 00:00 420.41 [S_Entry] q=264.2266 pnl=11082.6 |
| QCkIgf3z | a3 | COINBASE:ETHUSD 15m | ok | 322 | 324 | 0.0 -> 0.0 | 5.9 -> 100.0 | 79.8 -> 100.0 | 0 | #0: TV L 2025-08-07 13:45 3860.11 [Long] -> 2025-08-07 13:45 3867.57 [Exit Long] q=25.9059 pnl=193.25801 / ours L 2025-08-07 13:45 3860.11 [Long] -> 2025-08-07 13:45 3867.57 [Exit Long] q=25.9192 pnl=193.357 |
| Y41VPgEV | a3 | COINBASE:DOGEUSD 1H | ok | 105 | 104 | 0.0 -> 0.0 | 1.0 -> 1.0 | 99.0 -> 99.0 | 0 | #0: TV L 2021-07-26 00:00 0.1981 [Long] -> 2021-08-02 00:00 0.2042 [Close position order] q=252.0 pnl=1.527062 / ours L 2021-07-26 00:00 0.1981 [Long] -> 2021-08-02 00:00 0.2043 [Close position order] q=252 pnl=1.55226 |
| YjZcxrSY | a3 | COINBASE:ETHUSD 1m | ok | 605 | 950 | 0.0 -> 0.0 | 0.0 -> 0.0 | 0.0 -> 0.0 | 10 | #0: TV L 2024-11-11 00:53 3193.65 [Long] -> 2024-11-11 01:34 3211.02 [Exit Long] q=1.0 pnl=17.36999999999989 / ours S 2024-11-11 00:53 3193.65 [Short] -> 2024-11-11 01:06 3185.9 [Close entry(s) order Short] q=1 pnl=7.75 |
| ZmAd0aMi | a3 | COINBASE:BTCUSD 1D | ok | 84 | 41 | 0.0 -> 0.0 | 0.0 -> 0.0 | 38.1 -> 38.1 | 0 | #0: TV L 2011-12-14 00:00 3.0 [LONG] -> 2012-02-16 00:00 5.0 [Close entry(s) order LONG] q=3330.00333 pnl=6633.3667 / ours L 2015-10-09 00:00 244.35 [LONG] -> 2016-01-17 00:00 378.46 [Close entry(s) order LONG] q=40.8840 |
| byjop8YP | a3 | COINBASE:ETHUSD 15m | ok | 322 | 324 | 0.0 -> 0.0 | 5.9 -> 100.0 | 79.8 -> 100.0 | 0 | #0: TV L 2025-08-07 13:45 3860.11 [Long] -> 2025-08-07 13:45 3867.57 [Exit Long] q=25.9059 pnl=193.25801 / ours L 2025-08-07 13:45 3860.11 [Long] -> 2025-08-07 13:45 3867.57 [Exit Long] q=25.9192 pnl=193.357 |
| kbYTJ8V2 | a3 | COINBASE:ETHUSD 1D | ok | 300 | 327 | 0.0 -> 0.0 | 0.7 -> 0.7 | 51.0 -> 57.0 | 1 | #0: TV S 2016-12-18 00:00 7.83 [Short] -> 2016-12-28 00:00 7.49 [Exit Short] q=318.7181 pnl=105.922775 / ours S 2016-12-16 00:00 7.84 [Short] -> 2016-12-28 00:00 7.49 [Exit Short] q=319.5333 pnl=109.387 |

## Unmapped inputs

- **0BcdTWoV**: in_53 'Calculate Strategy on every History Tick'
- **0GhXXwWS**: in_31 'Calculate Strategy on every History Tick'
- **0moOi6G5**: in_31 'Calculate Strategy on every History Tick'
- **1BJZkv2N**: in_39 'Calculate Strategy on every History Tick'
- **1ZzK4sYH**: in_5 'Line\xa0Source' (value '7D7fZX$12'); in_8 'Line\xa0Source' (value '7D7fZX$11'); in_45 'Trail\xa0TP2'; in_46 'Trail\xa0Side'; in_47 'Trail\xa0Level'; in_52 'Trail\xa0TP3'; in_53 'Trail\xa0Side'; in_54 'Trail\xa0Level'; in_59 'Trail\xa0Side'; in_60 'Trail\xa0Level'; in_66 'Trail\xa0Side'; in_67 'Trail\xa0Level'; in_72 'Trail\xa0TP2'; in_73 'Trail\xa0Side'; in_74 'Trail\xa0Level'; in_79 'Trail\xa0TP3'; in_80 'Trail\xa0Side'; in_81 'Trail\xa0Level'
- **2EEuy0st**: in_10 'Choose Calculation Mode'; in_11 'Length'
- **2m81w52Q**: in_0 'Length'
- **3F1KQb6D**: in_44 'Calculate Strategy on every History Tick'
- **69ZFfJ5L**: in_25 'Calculate Strategy on every History Tick'
- **6MsOzaoy**: in_38 'Calculate Strategy on every History Tick'
- **71yKm18B**: in_37 'Calculate Strategy on every History Tick'
- **800ndgbX**: in_1 'Stop Loss (%)'; in_2 'Swing High Length'; in_3 'Swing Low Length'; in_4 'SMA Length'; in_5 'Order Block Length'; in_6 'Show Monthly Monthly Performance ?'; in_10 'Month/Year Heading Color'; in_11 'Month PnL Data Color'; in_12 'Year PnL Data Color'
- **97S8QHLT**: in_42 'Calculate Strategy on every History Tick'
- **ABYnIcdl**: in_7 'Show BoS (color)'; in_9 'Show MSS (color)'; in_11 'Bullish Order Blocks To Show (color)'; in_13 'Bearish Order Blocks To Show (color)'; in_15 'Bullish Breaker Blocks To Show (color)'; in_17 'Bearish Breaker Blocks To Show (color)'; in_19 'Bullish Rejection Blocks To Show (color)'; in_21 'Bearish Rejection Blocks To Show (color)'; in_23 'Strong Highs To Show (color)'; in_25 'Strong Lows To Show (color)'; in_28 'FVG Up To Show (color)'; in_30 'FVG Down To Show (color)'; in_32 'Up Displacements To Show (color)'; in_34 'Down Displacements To Show (color)'; in_37 'Previous Bar High (color)'; in_39 'Previous Bar Low (color)'; in_47 'Po3 Timeframe (bool)'; in_49 'Po3 Timeframe 2 (bool)'; in_98 'Calculated bars'
- **AR2MUnwH**: in_34 'Calculate Strategy on every History Tick'
- **ATF5bdhc**: in_62 'Calculate Strategy on every History Tick'
- **CQU0ksVC**: in_41 'Calculate Strategy on every History Tick'
- **EcEYc8ap**: in_65 'Calculate Strategy on every History Tick'
- **FDeprmix**: in_38 'Calculate Strategy on every History Tick'
- **GoeqO1ev**: in_51 'Calculate Strategy on every History Tick'
- **IWsVZZLF**: in_45 'Calculate Strategy on every History Tick'
- **KHBR2H0R**: in_49 'Calculate Strategy on every History Tick'
- **NEl8zZ7c**: in_41 'Calculate Strategy on every History Tick'
- **NMag7dki**: in_0 'RSI Length'; in_1 'Source'; in_2 'RSI Base'; in_3 'MA Type'; in_4 'EMARSI Length'; in_5 'Deviation from Median'; in_6 'BB StdDev'; in_7 'Use Adaptive Scaling'; in_8 'Minimum Tick Size'; in_9 'Maximum Scaling Factor'; in_10 'Scaling Method'; in_11 'Minimum Trend Duration (bars)'; in_12 'Use Filtered Signals'; in_13 'Enable Trailing Stop'; in_14 'Trailing Stop %'; in_15 'Enable Take Profit'; in_16 'Take Profit %'; in_17 'Position Size'; in_18 'Show Signal Markers'; in_19 'Show RSI Line'; in_20 'Show RSI MA'; in_21 'Bullish Signal Color'; in_22 'Bearish Signal Color'; in_23 'ATR Period'; in_24 'RSI > EMA (color, inline up)'; in_25 'RSI < EMA (color, inline dn)'; in_26 'RSI > EMA (color, inline up)'; in_27 'RSI < EMA (color, inline dn)'
- **On7JaUut**: in_79 'Calculate Strategy on every History Tick'
- **PGMAHksx**: in_37 'Calculate Strategy on every History Tick'
- **W67tJltC**: in_59 'Calculate Strategy on every History Tick'
- **X0F9OE4L**: in_41 'Calculate Strategy on every History Tick'
- **YdPN7mVe**: in_74 'Calculate Strategy on every History Tick'
- **YjZcxrSY**: in_0 'EMA Period'; in_1 'SMA Period'; in_2 'ATR Multiplier for Stop Loss'; in_3 'Profit Target Multiplier'; in_4 'Bollinger Band Length'; in_5 'Bollinger Band Multiplier'; in_6 'RSI Overbought Level'; in_7 'RSI Oversold Level'; in_8 'ADX Threshold'; in_9 'Cooldown Bars'
- **Z8EhgIzs**: in_132 'Calculate Strategy on every History Tick'
- **a6BZNE1n**: in_43 'Calculate Strategy on every History Tick'
- **bKaDsgIz**: in_49 'Calculate Strategy on every History Tick'
- **bWCnYln2**: in_46 'Calculate Strategy on every History Tick'
- **fB8YZHDd**: in_35 'Calculate Strategy on every History Tick'
- **gqaZYhUN**: in_42 'Calculate Strategy on every History Tick'
- **jPrnA45h**: in_36 'Calculate Strategy on every History Tick'
- **jSNZ1CmV**: in_68 'Calculate Strategy on every History Tick'
- **kbYTJ8V2**: in_39 'Calculate Strategy on every History Tick'
- **yTiTmBLU**: in_53 'Calculate Strategy on every History Tick'

## Engine rounds after the first aligned report

| run | full % | near % | time % | signal % | 100 % |
|---|---|---|---|---|---|
| c491ab9 | 57.0 | 63.1 | 78.9 | - | 29 |
| 3942782 (last leg, 0-tick trail, islastconfirmedhistory) | 57.2 | 66.1 | 80.1 | 86.7 | 30 |
| 9671797 (trail live from issuing close, moved trail restarts) | 57.3 | 66.3 | 80.1 | 86.7 | 31 |

No strategy lost more than 1 pt in any round. Gains in 9671797: d117dN6D 97.5 -> 100, 6I0p6rPM 14.8 -> 18.3,
gqaZYhUN near 64.1 -> 81.1, 69ZFfJ5L 26.1 -> 27.6. Rejected hypotheses: see REPORT_batch4.md.

Remaining FIFO/grid losers: ABkXz6BY's divergence (2026-02-11) comes from two strategy.close() calls on one bar
(16:00 L33 + L34; TV shows only the L34 fill), and later from a close("L32") that closes two entries' worth (66.79).
Neither "the replaced close is a no-op" (current) nor "the replaced close retires its id" fits both; still open.
8ltrS3Yg: the first miss (#18, 2022-01-04 16:00 short) needs a pivot high within 0.5 % of 151.7, but our
Binance LTCUSDT 2H data has last_ph 153.4, which points to the feed.
