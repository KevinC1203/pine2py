"""Catalogue of Pine built-ins known to the front-end.

This is the *builtin ABI*: every function listed here must be implemented by
any runtime (reference Python runtime: `pine2py.runtime.lib`; future Rust core).
Names are Pine dotted names; the Python runtime implements `a.b.c` as `a_b_c`.
Semantics follow the public TradingView Pine Script Reference Manual.
"""

# Built-in variables that change per bar (read from the context).
BAR_SERIES = {"open", "high", "low", "close", "volume", "time", "time_close",
              "hl2", "hlc3", "ohlc4", "hlcc4", "bar_index"}

BUILTIN_VARS = BAR_SERIES | {
    "last_bar_index", "last_bar_time", "timenow", "na",
    "label.all", "line.all", "box.all", "table.all", "linefill.all", "polyline.all",
    "ask", "bid",          # v6: only on the 1T (tick) timeframe, na on every other timeframe
    "year", "month", "weekofyear", "dayofmonth", "dayofweek", "hour", "minute", "second",
    "time_tradingday",
    "barstate.isfirst", "barstate.islast", "barstate.ishistory", "barstate.isrealtime",
    "barstate.isnew", "barstate.isconfirmed", "barstate.islastconfirmedhistory",
    "syminfo.mintick", "syminfo.country", "syminfo.industry", "syminfo.sector", "syminfo.mincontract", "syminfo.minmove", "syminfo.pricescale", "syminfo.pointvalue", "syminfo.ticker", "syminfo.tickerid",
    "syminfo.timezone", "syminfo.currency", "syminfo.basecurrency", "syminfo.type",
    "syminfo.prefix", "syminfo.description", "syminfo.root", "syminfo.session",
    "timeframe.period", "timeframe.multiplier", "timeframe.isintraday", "timeframe.isdaily",
    "timeframe.isweekly", "timeframe.ismonthly", "timeframe.isminutes", "timeframe.isseconds",
    "timeframe.isdwm",
    "ta.tr",
    "strategy.position_size", "strategy.position_avg_price", "strategy.equity",
    "strategy.netprofit", "strategy.openprofit", "strategy.closedtrades", "strategy.opentrades",
    "strategy.initial_capital", "strategy.grossprofit", "strategy.grossloss",
    "strategy.wintrades", "strategy.losstrades", "strategy.eventrades",
    "strategy.max_drawdown", "strategy.max_runup", "strategy.position_entry_name",
    "strategy.account_currency",
    "strategy.max_drawdown_percent", "strategy.max_runup_percent", "strategy.netprofit_percent",
}

# Constant built-ins with concrete values.  Anything else under a namespace in
# CONST_NAMESPACES becomes the string "<dotted name>" (style enums etc).
CONSTANTS = {
    "strategy.long": "long", "strategy.short": "short",
    "strategy.fixed": "fixed", "strategy.cash": "cash",
    "strategy.percent_of_equity": "percent_of_equity",
    "strategy.commission.percent": "percent",
    "strategy.commission.cash_per_contract": "cash_per_contract",
    "strategy.commission.cash_per_order": "cash_per_order",
    "strategy.direction.all": "all", "strategy.direction.long": "long",
    "strategy.direction.short": "short",
    "strategy.oca.none": "none", "strategy.oca.cancel": "cancel", "strategy.oca.reduce": "reduce",
    "math.pi": 3.141592653589793, "math.e": 2.718281828459045,
    "math.phi": 1.618033988749895, "math.rphi": 0.6180339887498949,
    "dayofweek.sunday": 1, "dayofweek.monday": 2, "dayofweek.tuesday": 3,
    "dayofweek.wednesday": 4, "dayofweek.thursday": 5, "dayofweek.friday": 6,
    "dayofweek.saturday": 7,
    "color.aqua": "#00BCD4", "color.black": "#363A45", "color.blue": "#2196F3",
    "color.fuchsia": "#E040FB", "color.gray": "#787B86", "color.green": "#4CAF50",
    "color.lime": "#00E676", "color.maroon": "#880E4F", "color.navy": "#311B92",
    "color.olive": "#808000", "color.orange": "#FF9800", "color.purple": "#9C27B0",
    "color.red": "#F23645", "color.silver": "#B2B5BE", "color.teal": "#089981",
    "color.white": "#FFFFFF", "color.yellow": "#FDD835",
}

CONST_NAMESPACES = {
    "color", "plot", "shape", "location", "size", "display", "position", "extend",
    "xloc", "yloc", "text", "line", "label", "hline", "barmerge", "format", "scale",
    "order", "currency", "adjustment", "dividends", "earnings", "splits", "alert",
    "font", "session", "settlement_as_close", "backadjustment", "dayofweek", "box",
    "table", "linefill", "polyline", "strategy",
}

# Stateful functions: get a call-site id and a private state dict.
TA_FUNCS = {
    "ta.sma", "ta.ema", "ta.rma", "ta.wma", "ta.vwma", "ta.atr", "ta.tr", "ta.rsi",
    "ta.highest", "ta.lowest", "ta.highestbars", "ta.lowestbars",
    "ta.crossover", "ta.crossunder", "ta.cross", "ta.change", "ta.stdev", "ta.variance",
    "ta.supertrend", "ta.cum", "ta.barssince", "ta.valuewhen", "ta.rising", "ta.falling",
    "ta.mom", "ta.roc", "ta.macd", "ta.bb", "ta.dev", "ta.pivothigh", "ta.pivotlow",
    "math.sum", "fixnan",
}

PURE_FUNCS = {
    "na", "nz", "int", "float", "bool", "string", "timestamp",
    "math.abs", "math.ceil", "math.floor", "math.round", "math.max", "math.min",
    "math.sqrt", "math.pow", "math.log", "math.log10", "math.exp", "math.sign",
    "math.avg", "math.sin", "math.cos", "math.tan", "math.asin", "math.acos", "math.atan",
    "math.todegrees", "math.toradians", "math.round_to_mintick",
    "str.tostring", "str.format", "str.replace", "str.format_time", "str.length", "str.contains", "str.upper", "str.lower",
    "str.replace_all", "str.tonumber", "str.startswith", "str.endswith",
    "color.new", "color.rgb", "color.r", "color.g", "color.b", "color.t", "color.from_gradient",
    "array.new", "array.new_float", "array.new_int", "array.new_bool", "array.new_string",
    "array.from", "array.push", "array.pop", "array.get", "array.set", "array.size",
    "array.clear", "array.sum", "array.avg", "array.max", "array.min", "array.shift",
    "array.unshift", "array.insert", "array.remove", "array.includes", "array.indexof",
    "array.slice", "array.copy", "array.first", "array.last", "array.sort", "array.stdev",
    "array.reverse",
    "year", "month", "dayofmonth", "dayofweek", "hour", "minute", "second",
    "strategy.closedtrades.profit", "strategy.closedtrades.entry_price",
    "strategy.closedtrades.exit_price", "strategy.closedtrades.entry_bar_index",
    "strategy.closedtrades.exit_bar_index", "strategy.closedtrades.size",
    "strategy.opentrades.entry_price", "strategy.opentrades.size",
    "strategy.opentrades.profit", "strategy.opentrades.entry_bar_index",
}

STRATEGY_FUNCS = {
    "strategy.entry", "strategy.order", "strategy.close", "strategy.close_all",
    "strategy.exit", "strategy.cancel", "strategy.cancel_all",
}

INPUT_FUNCS = {
    "input", "input.int", "input.float", "input.bool", "input.string", "input.source",
    "input.timeframe", "input.session", "input.color", "input.symbol", "input.time",
    "input.price", "input.text_area",
}

# Visual / alert functions: recorded (plot) or no-ops in the runtime.
VISUAL_FUNCS = {
    "plot", "plotshape", "plotchar", "plotarrow", "plotcandle", "plotbar", "bgcolor",
    "barcolor", "fill", "hline", "alertcondition", "alert", "max_bars_back",
    "label.new", "label.delete", "line.new", "line.delete", "box.new", "box.delete",
    "table.new", "table.cell", "log.info", "log.warning", "log.error", "runtime.error",
}
VISUAL_PREFIXES = ("label.set_", "line.set_", "box.set_", "table.cell_set_", "linefill.")

DECLARATIONS = {"strategy", "indicator", "study", "library"}

UNSUPPORTED_HINT = {
    "request.security": "multi-timeframe/symbol requests are not supported in v0.1",
}


def classify_call(name: str):
    """Return the IR call kind for a builtin dotted name, or None if unknown."""
    if name in TA_FUNCS:
        return "ta"
    if name in STRATEGY_FUNCS:
        return "strategy"
    if name in INPUT_FUNCS:
        return "input"
    if name in VISUAL_FUNCS or name.startswith(VISUAL_PREFIXES):
        return "visual"
    if name in PURE_FUNCS:
        return "builtin"
    return None


def classify_ref(name: str):
    """Classify a dotted reference used as a value: 'var', 'const' or None."""
    if name in CONSTANTS:
        return "const"
    if name in BUILTIN_VARS:
        return "var"
    if name in CONSTANTS:
        return "const"
    root = name.split(".", 1)[0]
    if "." in name and root in CONST_NAMESPACES and name not in TA_FUNCS:
        return "const"
    return None


def const_value(name: str):
    return CONSTANTS.get(name, name)


ROOT_NAMESPACES = {n.split(".", 1)[0] for n in
                   (BUILTIN_VARS | set(CONSTANTS) | TA_FUNCS | PURE_FUNCS | STRATEGY_FUNCS |
                    INPUT_FUNCS | VISUAL_FUNCS) if "." in n} | CONST_NAMESPACES | {"request", "ta", "math", "str", "array", "input", "matrix", "footprint", "volume_row"}


# ---------------------------------------------------------------------------
# Additional built-ins (v0.2)
TA_FUNCS |= {
    "ta.stoch", "ta.cci", "ta.mfi", "ta.sar", "ta.linreg", "ta.hma", "ta.alma", "ta.swma",
    "ta.dmi", "ta.vwap", "ta.percentrank", "ta.correlation", "ta.wpr", "ta.kc", "ta.kcw",
    "ta.bbw", "ta.median", "ta.range", "ta.tsi", "ta.cog", "ta.cmo", "ta.max", "ta.min",
    "ta.obv", "ta.accdist", "ta.percentile_nearest_rank", "ta.percentile_linear_interpolation",
    "ta.mode", "ta.rci", "ta.wad", "ta.pvt", "ta.nvi", "ta.pvi", "ta.iii", "ta.wvad",
}
BUILTIN_VARS |= {"ta.obv", "ta.vwap", "ta.accdist", "ta.wad", "ta.pvt", "ta.nvi", "ta.pvi",
                 "ta.iii", "ta.wvad", "session.isfirstbar", "session.islastbar",
                 "session.ismarket", "session.isfirstbar_regular", "session.islastbar_regular",
                 "strategy.position_entry_name", "strategy.margin_liquidation_price",
                 "strategy.opentrades.capital_held", "chart.is_heikinashi", "chart.is_standard",
                 "barstate.isfirstconfirmedhistory", "syminfo.volumetype", "dividends.future_amount",
                 "time_close", "timeframe.main_period", "chart.bg_color", "chart.fg_color",
                 "chart.left_visible_bar_time", "chart.right_visible_bar_time",
                 "syminfo.minmove", "syminfo.pricescale", "strategy.closedtrades.first_index"}
PURE_FUNCS |= {
    "str.split", "str.substring", "str.pos", "str.match", "str.repeat", "str.trim",
    "math.random", "array.fill", "array.concat", "array.join", "array.median", "array.range",
    "array.abs", "array.every", "array.some", "array.lastindexof", "array.new_color",
    "array.new_label", "array.new_line", "array.new_box", "array.sort_indices", "array.variance",
    "array.percentrank", "array.mode", "array.binary_search",
    "array.percentile_nearest_rank", "array.percentile_linear_interpolation",
    "array.new_linefill", "array.new_table", "array.new_polyline",
    "map.new", "map.put", "map.get", "map.contains", "map.keys", "map.values", "map.size",
    "map.remove", "map.clear", "map.copy",
    "timeframe.in_seconds", "timeframe.from_seconds", "ticker.new", "ticker.heikinashi", "timeframe.change",
    "ticker.standard", "ticker.modify", "syminfo.prefix", "na", "time_close", "weekofyear",
    "input.enum", "str.tostring", "color.from_gradient", "nz",
    "strategy.closedtrades.entry_time", "strategy.closedtrades.exit_time",
    "strategy.closedtrades.commission", "strategy.closedtrades.entry_id",
    "strategy.closedtrades.exit_id", "strategy.closedtrades.entry_comment", "strategy.closedtrades.exit_comment", "strategy.opentrades.entry_comment", "strategy.opentrades.max_drawdown", "strategy.opentrades.max_runup", "strategy.opentrades.profit_percent", "strategy.closedtrades.max_runup",
    "strategy.closedtrades.max_drawdown", "strategy.closedtrades.profit_percent",
    "strategy.opentrades.entry_time", "strategy.opentrades.entry_id",
    "strategy.opentrades.commission", "strategy.convert_to_account", "strategy.convert_to_symbol",
    "strategy.default_entry_qty",
    "strategy.closedtrades.max_drawdown_percent", "strategy.closedtrades.max_runup_percent",
    "strategy.opentrades.max_drawdown_percent", "strategy.opentrades.max_runup_percent",
}
INPUT_FUNCS |= {"input.enum"}
PURE_FUNCS -= {"input.enum"}
STRATEGY_FUNCS |= {"strategy.risk.allow_entry_in", "strategy.risk.max_drawdown",
                   "strategy.risk.max_intraday_loss", "strategy.risk.max_cons_loss_days",
                   "strategy.risk.max_intraday_filled_orders", "strategy.risk.max_position_size",
                   "strategy.close_all"}
VISUAL_FUNCS |= {"plotarrow", "barcolor", "label.get_x", "label.get_y", "label.get_text",
                 "line.get_price", "line.get_x1", "line.get_x2", "line.get_y1", "line.get_y2",
                 "box.get_top", "box.get_bottom", "box.get_left", "box.get_right", "table.clear",
                 "table.delete", "table.merge_cells", "label.copy", "line.copy", "box.copy",
                 "linefill.new", "polyline.new", "chart.point.new", "chart.point.from_index",
                 "chart.point.from_time", "chart.point.now", "line.extend", "library"}
VISUAL_PREFIXES = VISUAL_PREFIXES + ("polyline.", "log.", "chart.point.", "table.set_")
CONSTANTS.update({
    "barmerge.gaps_off": False, "barmerge.gaps_on": True,
    "barmerge.lookahead_off": False, "barmerge.lookahead_on": True,
    "strategy.commission.percent": "percent",
})

# ---------------------------------------------------------------------------
# Legacy (Pine v1-v4) names -> v5/v6 names.  Applied to un-namespaced names
# that are not user symbols, and to v4 namespaces renamed in v5.
LEGACY_FUNCS = {n.split(".", 1)[1]: n for n in TA_FUNCS if n.startswith("ta.")}
LEGACY_FUNCS.update({n.split(".", 1)[1]: n for n in PURE_FUNCS if n.startswith("math.")})
LEGACY_FUNCS.update({
    "sum": "math.sum", "security": "request.security", "tostring": "str.tostring", "color": "color.new",
    "tonumber": "str.tonumber", "study": "indicator", "iff": "iff",
    "financial": "request.financial", "quandl": "request.quandl",
    "tickerid": "ticker.new", "heikinashi": "ticker.heikinashi", "heikenashi": "ticker.heikinashi", "renko": "ticker.renko",
    "atr": "ta.atr", "tr": "ta.tr", "random": "math.random",
    "max": "math.max", "min": "math.min", "abs": "math.abs", "round": "math.round",
    "sqrt": "math.sqrt", "pow": "math.pow", "log": "math.log", "log10": "math.log10",
    "exp": "math.exp", "sign": "math.sign", "avg": "math.avg", "ceil": "math.ceil",
    "floor": "math.floor", "sin": "math.sin", "cos": "math.cos", "tan": "math.tan",
    "asin": "math.asin", "acos": "math.acos", "atan": "math.atan", "todegrees": "math.todegrees",
    "toradians": "math.toradians", "offset": "offset", "valuewhen": "ta.valuewhen",
    "barssince": "ta.barssince", "cum": "ta.cum", "correlation": "ta.correlation",
    "pivothigh": "ta.pivothigh", "pivotlow": "ta.pivotlow", "linreg": "ta.linreg",
    "linebreak": "ticker.linebreak", "kagi": "ticker.kagi", "pointfigure": "ticker.pointfigure",
    "earnings": "request.earnings", "dividends": "request.dividends", "splits": "request.splits",
})
# Non-standard chart tickers: accepted so scripts that only offer them as an option still
# transpile; requesting data from one raises NotImplementedError at run time.
# Fundamentals requests: no data source -> na (+ a run-time warning).
PURE_FUNCS |= {"matrix.new", "matrix.get", "matrix.set", "matrix.rows", "matrix.columns",
               "matrix.elements_count", "matrix.fill", "matrix.row", "matrix.col", "matrix.copy",
               "matrix.add_row", "matrix.add_col", "matrix.remove_row", "matrix.remove_col",
               "matrix.max", "matrix.min", "matrix.avg"}
PURE_FUNCS |= {"request.footprint", "footprint.buy_volume", "footprint.sell_volume", "footprint.delta", "footprint.total_volume", "footprint.poc", "footprint.vah", "footprint.val", "footprint.get_row_by_price", "footprint.rows", "volume_row.up_price", "volume_row.down_price", "volume_row.buy_volume", "volume_row.sell_volume", "volume_row.delta", "volume_row.total_volume", "volume_row.has_buy_imbalance", "volume_row.has_sell_imbalance"}
PURE_FUNCS |= {"array.binary_search_leftmost", "array.binary_search_rightmost", "array.standardize"}
PURE_FUNCS |= {"ticker.renko", "ticker.linebreak", "ticker.kagi", "ticker.pointfigure",
               "request.earnings", "request.dividends", "request.splits"}
LEGACY_VARS = {
    "tickerid": "syminfo.tickerid", "ticker": "syminfo.ticker", "period": "timeframe.period",
    "interval": "timeframe.multiplier", "isintraday": "timeframe.isintraday",
    "isdaily": "timeframe.isdaily", "isweekly": "timeframe.isweekly",
    "ismonthly": "timeframe.ismonthly", "isdwm": "timeframe.isdwm",
    "isminutes": "timeframe.isminutes", "isseconds": "timeframe.isseconds",
    "mintick": "syminfo.mintick", "obv": "ta.obv", "vwap": "ta.vwap", "accdist": "ta.accdist",
    "tr": "ta.tr", "iii": "ta.iii", "nvi": "ta.nvi", "pvi": "ta.pvi", "pvt": "ta.pvt",
    "wad": "ta.wad", "wvad": "ta.wvad", "timenow": "timenow", "session": "syminfo.session",
    "currency": "syminfo.currency",
}
LEGACY_CONSTS = {
    # v1-v3 bare colors / enums
    **{c: "color." + c for c in ("aqua", "black", "blue", "fuchsia", "gray", "green", "lime",
                                  "maroon", "navy", "olive", "orange", "purple", "red", "silver",
                                  "teal", "white", "yellow")},
    "integer": "input.integer", "float": "input.float", "bool": "input.bool", "string": "input.string",
    "symbol": "input.symbol", "resolution": "input.resolution", "source": "input.source",
    "session": "input.session", "long": "strategy.long", "short": "strategy.short",
    "line": "plot.style_line", "linebr": "plot.style_linebr", "histogram": "plot.style_histogram",
    "cross": "plot.style_cross", "area": "plot.style_area", "columns": "plot.style_columns",
    "circles": "plot.style_circles", "stepline": "plot.style_stepline",
    "dashed": "hline.style_dashed", "dotted": "hline.style_dotted", "solid": "hline.style_solid",
}
# v4 namespace members renamed in v5
LEGACY_NS = {"input.integer": "input.int", "input.resolution": "input.timeframe",
             "plot.style_dashed": "plot.style_line"}
