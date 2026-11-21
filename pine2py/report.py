"""Trade list / summary export."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone


def fmt_time(ms) -> str:
    return datetime.fromtimestamp(ms / 1000.0, timezone.utc).strftime("%Y-%m-%d %H:%M")


TRADE_COLUMNS = ["trade_no", "direction", "entry_signal", "entry_time_utc", "entry_price",
                 "exit_signal", "exit_comment", "exit_time_utc", "exit_price", "qty",
                 "net_pnl", "net_pnl_pct", "cum_pnl", "run_up", "drawdown", "commission"]


def trade_rows(trades):
    cum = 0.0
    for t in trades:
        cum += t.net_pnl
        yield {
            "trade_no": t.trade_no,
            "direction": "long" if t.direction > 0 else "short",
            "entry_signal": t.entry_id,
            "entry_time_utc": fmt_time(t.entry_time),
            "entry_price": t.entry_price,
            "exit_signal": t.exit_signal,
            "exit_comment": t.exit_comment or "",
            "exit_time_utc": fmt_time(t.exit_time),
            "exit_price": t.exit_price,
            "qty": t.qty,
            "net_pnl": t.net_pnl,
            "net_pnl_pct": t.pnl_pct,
            "cum_pnl": cum,
            "run_up": t.run_up,
            "drawdown": t.drawdown,
            "commission": t.commission,
        }


def write_trades_csv(trades, path, fmt="flat"):
    with open(path, "w", newline="") as f:
        if fmt == "tv":
            # TradingView "List of Trades" layout: an Exit row and an Entry row per trade
            w = csv.writer(f)
            w.writerow(["Trade #", "Type", "Signal", "Date/Time", "Price", "Contracts", "Profit",
                        "Profit %", "Cum. Profit", "Run-up", "Drawdown"])
            for r in trade_rows(trades):
                side = "long" if r["direction"] == "long" else "short"
                w.writerow([r["trade_no"], f"Exit {side}", r["exit_signal"], r["exit_time_utc"],
                            r["exit_price"], r["qty"], r["net_pnl"], r["net_pnl_pct"], r["cum_pnl"],
                            r["run_up"], r["drawdown"]])
                w.writerow([r["trade_no"], f"Entry {side}", r["entry_signal"], r["entry_time_utc"],
                            r["entry_price"], r["qty"], r["net_pnl"], r["net_pnl_pct"], r["cum_pnl"],
                            r["run_up"], r["drawdown"]])
            return
        w = csv.DictWriter(f, fieldnames=TRADE_COLUMNS)
        w.writeheader()
        for r in trade_rows(trades):
            w.writerow(r)


def write_summary(summary, path):
    with open(path, "w") as f:
        json.dump(summary, f, indent=1)


def format_summary(s: dict) -> str:
    def n(v, d=2):
        return "n/a" if v is None else f"{v:,.{d}f}"
    lines = [
        f"Net profit        : {n(s['net_profit'])} ({n(s['net_profit_pct'])}%)",
        f"Gross profit/loss : {n(s['gross_profit'])} / {n(s['gross_loss'])}",
        f"Profit factor     : {n(s['profit_factor'], 3)}",
        f"Closed trades     : {s['closed_trades']}  (win {s['winning_trades']}, loss {s['losing_trades']}, "
        f"{n(s['percent_profitable'])}% profitable)",
        f"Open trades       : {s['open_trades']}  open P&L {n(s['open_profit'])}",
        f"Commission paid   : {n(s['commission_paid'])}",
        f"Max drawdown      : {n(s['max_drawdown'])}  (bar-close equity)",
        f"Margin calls      : {s['margin_calls']}",
        f"Final equity      : {n(s['final_equity'])}",
    ]
    return "\n".join(lines)
