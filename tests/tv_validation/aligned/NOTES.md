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
