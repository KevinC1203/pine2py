# Architecture

```
 .pine ──► Lexer ──► Parser ──► AST ──► Semantic pass / lowering ──► IR ──┬─► Python codegen ──► script.py ──► pine2py.runtime (pure Python)
          (tokens,   (recursive  (dataclasses,  (scopes, storage classes,  │                                    Engine / Context / Broker / lib
           INDENT/    descent +   pine2py/ast)   call-site ids, decl       │
           DEDENT)    Pratt)                     extraction)               └─► JSON (pine2py ir)  ──► future Rust engine (PyO3)
```

| Stage | Module | Notes |
|---|---|---|
| Lexer | `pine2py/lexer.py` | Hand-written. Emits NEWLINE/INDENT/DEDENT; line wrapping (indent not a multiple of 4, open brackets, trailing operator); `//@version` and other `//@` annotations collected separately. |
| Parser | `pine2py/parser.py` | Own grammar (EBNF in the module docstring). Recursive descent for statements, Pratt for expressions with the manual's precedence table. |
| AST | `pine2py/ast.py` | Dataclasses; `ast.dump()` for debugging (`pine2py ast`). |
| Semantic + lowering | `pine2py/lower.py` | Scopes, var/varip, basic types, function defs, tuple decl/returns, history detection, call-site ids, `strategy()/indicator()` extraction, lowering of `if/switch/for/while` values. |
| IR | `pine2py/ir.py` | Resolved, JSON-serialisable. **This is the stable boundary.** |
| Codegen | `pine2py/codegen.py` | IR → Python class `Script(ScriptBase)` with `on_bar(ctx)`. |
| Runtime | `pine2py/runtime/` | `series.py` (na, Series), `lib.py` (builtins), `broker.py` (emulator), `engine.py` (Context, Engine, CSV), `live.py` (live skeleton). |

## Why a hand-written lexer/parser instead of ANTLR4

* Pine's layout rules (4-space blocks, *wrapping = indent that is not a multiple of 4*,
  brackets suspend layout) need a custom token source with lookahead in ANTLR anyway,
  i.e. hand-written code in the target language plus the generated parser.
* The ANTLR tool needs a Java toolchain at build time (none on this box); the
  generated Python parser is also notably slow for large inputs.
* Pine's expression grammar is small; Pratt parsing gives precise, friendly error
  messages (`line/col`) and makes context-sensitive spots easy (typed declarations
  `float x = ...`, generic calls `array.new<float>()` vs `<`, `if` as a value).
* No third-party grammar is involved, which keeps provenance clean (the public
  ANTLR Pine grammar is LGPL).
The grammar is documented in `parser.py`, so moving to ANTLR later remains possible.

## IR (format `pine2py-ir`, `irVersion` 1)

`Module { irVersion, version, declaration{kind,args}, inputs[], slots[], functions[], body[], builtin_hist[], warnings[] }`

`irVersion` is the frozen schema (`schemas/ir.v1.json`). `version` is the Pine `//@version`. `format_version` is kept equal to `irVersion`.

**Slots** – every variable after name resolution: `{id, name, owner, mode, type, storage}`

| storage | meaning | Python runtime | Rust engine (planned) |
|---|---|---|---|
| `local`   | per-execution value, no history | Python local | register / stack |
| `global`  | top-level value read inside functions | `self.g*` attribute | frame cell |
| `persist` | `var`/`varip` without history | `self.p*` or frame dict | frame cell (+ rollback for `var`) |
| `series`  | history read with `x[n]` | `Series` ring buffer | ring buffer |

**Expressions**: `Const, Na, Load(slot), LoadHist(slot, off), Builtin(name), BuiltinHist(name, off),
ExprHist(slot, expr, off), Call(kind, name, args, kwargs, callsite, meta), BinOp, Unary, Cond, Tuple`.
`Call.kind` ∈ `ta | user | builtin | strategy | input | visual`.

**Statements**: `Declare(slot, value)` (for `var`/`varip` the value is evaluated only once),
`Assign`, `TupleAssign`, `ExprStmt`, `If`, `ForRange` (end inclusive, direction inferred),
`ForIn`, `While`, `Break`, `Continue`, `Return`.

**Call sites and state frames.** Every stateful call (`ta.*`, `math.sum`, `fixnan`, user
functions) has a `callsite` integer unique within its enclosing function / main body. State is a
tree of frames keyed by call-site path, so each textual call owns independent history, exactly as
in Pine. A user function is `stateful` if it owns series/persist slots or makes stateful calls; the
frame is passed only to stateful functions.

**History semantics.** A series slot pushes a value the first time it is written during a bar
(later writes overwrite). History is therefore *per execution*, matching Pine for code in local
blocks that does not run on every bar.

## Runtime ABI (what generated code may use)

* `ScriptBase` subclass with `__init__(ctx)` and `on_bar(ctx)`; `META`, `INPUTS` class attributes.
* `ctx`: `open high low close volume time time_close hl2 hlc3 ohlc4 hlcc4 bar_index`,
  `bh(name, offset)` for built-in history, `prev_close`, `barstate_*`, `syminfo_*`, `timeframe_*`,
  calendar properties, `ta_tr`, `inp(index, default, var, title, source)`, `plot(i, title, value)`,
  `alert(msg)`, `strategy` (`entry/order/close/close_all/exit/cancel/cancel_all` + state properties),
  `broker`.
* builtins: Pine `a.b` → `a_b`, un-dotted → `f_name`; stateful `fn(st, ctx, *args)`, ctx-needing
  `fn(ctx, *args)`, pure `fn(*args)`. The catalogue is `pine2py/builtins.py` and is the contract a
  Rust core must implement.
* helpers: `NA, Series, sub, frame_series, expr_hist, div, mod, prange, truthy, UNSET`.

The bar loop is **not** in generated code. `Engine.step(bar)` does
`ctx.push_bar → broker.on_bar_open (fills at open, stop/limit path, margin) → script.on_bar →
broker.on_bar_close (process_orders_on_close fills, equity)`. Backtest feeds historical bars.
Live trading uses `LiveSession` (`runtime/live.py`): the same `step` builds the theoretical
position, and the session emits `OrderIntent` / `CancelIntent` values for the host. See
`docs/live-interface.md` and `docs/ir-live-semantics.md`. The IR carries `irVersion` 1
(`schemas/ir.v1.json`).

## Rust migration plan (PyO3)

1. **Phase A (drop-in kernels):** implement `pine2py.builtins` stateful functions and `Broker`
   in Rust with identical signatures; Python script still calls them. Low risk, measurable.
2. **Phase B (native engine):** a Rust crate loads the JSON IR, compiles slots to typed columns,
   frames to arenas, and runs the whole bar loop natively; Python only provides data and receives
   trades/plots (`engine.run(ir_json, bars_numpy) -> trades`). Parameter sweeps run in parallel in
   Rust. The reference Python runtime remains the oracle for differential tests (same IR, same
   bars → identical trades).
3. Live mode keeps Python for venue adapters; the Rust engine exposes `step(bar)` and
   `snapshot()/rollback()` for intrabar recalculation.
