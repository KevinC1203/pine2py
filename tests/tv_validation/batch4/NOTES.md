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
