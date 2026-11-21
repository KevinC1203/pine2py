# pine2py 對 TradingView 匯出逐筆驗證摘要

更新：2026-11-21 13:40（台北時間）。基準：Kevin 的 TradingView Strategy Tester 匯出（三批、共 300 個策略；第 3 批為 100 個 Binance／Coinbase 加密貨幣策略），逐筆比對方向、進出場 K 棒時間、價格（±½ tick）、數量與淨損益。「近似（near）」允許 ±1 tick、數量 0.1 %、損益 1 %。完整數字見 `REPORT.md`／`results.csv`。

## 整體結果

- 轉譯：300 個中只剩 qXp6AwrJ 失敗（引用未公開的 `FuturesTeller/FT_TV_template_lib`）。ABYnIcdl 已可轉譯並執行。報表的「Transpiled 297/300」另把 2 個 Dukascopy 逾時（1vXIDppF、llnohAze）算成未轉譯。
- **exact 層合計（三批，142 個策略）**：138 個可執行。41574 筆 TV 交易中 **50.7 % 完全吻合、54.1 % 近似吻合、時間吻合 69.3 %**（09:12 時為 49.6 / 52.8 / 66.5）；**29 個策略 100 % 吻合**。
  - 第 1 批 exact（18 個）：完全 68.1 %、近似 87.9 %、時間 96.9 %，6 個 100 %。
  - 第 2 批 exact（26 個）：完全 52.3 %、近似 52.7 %、時間 69.4 %，10 個 100 %。
  - 第 3 批 exact（98 個）：完全 47.4 %、近似 49.5 %、時間 63.1 %。
- **第 3 批（100 個）**：轉譯 100、可執行 98（2 個無資料來源：BITMEX:BVOL7D、CRYPTOCAP:OTHERS.D）；33221 筆交易中完全吻合 48.6 %、近似 50.8 %、時間吻合 66.4 %；13 個 100 % 吻合。
- 舊批次重跑唯一退步：1tMfiPij 少 1 筆、approx 層 9LxAa9HJ（皆來自「高週期 request.security 在圖表起點前也有歷史」這項變更；對齊資料集為小幅淨增）。
- approx 層（Yahoo / Dukascopy 代用資料）：完全吻合僅約 0.1 %。差距來自資料來源（CFD 報價商不同、期貨換月、Yahoo 盤中歷史只有近 60 天），不是引擎錯誤；刻意不針對此層過度擬合。
- none 層（15 個）：無免費資料（秒級週期、部分期貨合約月、HNX、TFEX、CRYPTOCAP、renko）。
- SuperTrend 範例：7/7 完全吻合。

## 對齊資料集 v2（126 個 Binance/Coinbase 策略，交易、輸入、屬性來自同一份快照）

依 Kevin 提供的 `/workspace/tv_export/v2_b1b87b3c/combined`，每個輸入設為報表值、每個屬性設為快照值。完整數字見 `REPORT_aligned.md`。

| 執行 | 策略 | 可執行 | TV 交易 | 完全 % | 近似 % | 時間 % | 100 % | 近似 ≥ 98 % |
|---|---|---|---|---|---|---|---|---|
| 對齊前（舊匯出欄位、原始碼預設） | 126 | 121 | 29636 | 30.7 | 34.2 | 52.6 | 23 | 38 |
| 10:52 | 126 | 121 | 29636 | 45.1 | 50.7 | 71.9 | 29 | 48 |
| **目前（c491ab9）** | 126 | 121 | 29636 | **57.0** | **63.1** | **78.9** | 29 | 50 |

最大進步：ATF5bdhc 22 → 92.8 %（4731 筆）、3VLM19TH 0.4 → 63.9 %、4b2zWsyX 0.6 → 92.9 %、JqHBw7D3 0 → 48.3 %（近似 100 %）、9pHwOZsM 0.6 → 29.7 %、8qSr57Sx 60 → 80 %、Y41VPgEV 時間 0 → 99 %、5f6Y0HS9 時間 0 → 97 %、2EEuy0st 時間 0 → 91 %、97S8QHLT 時間 61 → 74 %。

### 本輪新增、由匯出證據歸納的行為（皆有回歸測試；測試共 158 個，全數通過）

- **FIFO 平倉（手冊）**：`strategy.close(id)` 以該 id 的邏輯帳本數量平倉，實際從最舊的交易開始減少，數量記在該 id 的帳本上；ANY 規則維持依 id 平倉。
- **FIFO 平倉取代（黑箱，網格策略）**：較晚的 `strategy.close()` 取代尚未成交的平倉單。
- **已可成交的限價／停損進場**以收盤價計算數量（JqHBw7D3）；不可立即成交者仍以委託價計算（4BrEQ7T）。
- **孤兒出場單**：對應的進場既無持倉也無待成交委託時，於發出的 K 棒結束時捨棄（4b2zWsyX）。
- **`!=` 與 na 比較為 false**（手冊）。
- **calc_on_order_fills**（ATF5bdhc 黑箱）：
  - 開盤成交後的那次執行所下市價單，以同一開盤價成交（只有一輪）；
  - 第二輪（開盤平倉後再進場）的市價單在下一個 tick（高／低點）成交，並以該 tick 價格計算數量（01:27：0.07877，126.951 = 10 / 0.07877）；
  - 盤中（高低點路徑上）成交後的那次執行所下市價單，等到下一根 K 棒開盤才成交（00:54 移動停損出場後，於 00:57 開盤 0.077 再進場）；
  - 此類執行下的委託以該次執行所在 tick 的價格計算數量。
- 驗證工具：圖表週期可推斷為較粗的 W/D；高週期 `request.security` 會在圖表起點之前先取 400 根高週期歷史；對齊快取鍵包含 SYMBOL_FIX；新增商品修正 97S8QHLT → BINANCE:SOLUSDT.P、2EEuy0st → BINANCE:AXSUSDT（第一筆完全吻合），以及先前的 Y41VPgEV（DOGE）、5f6Y0HS9（TRX）、6I0p6rPM（ZEC）、BjLwxoH4（SOL）。

### 本輪試過但被證據否決

- 全域 500 根暖機（對齊集 14 個近似策略完全吻合 790 → 233 筆）。
- FIFO「每次平倉只平一筆進場」（56.2 %，9pHwOZsM、9MJHJreu、BjLwxoH4 大幅退步）。
- crossover 前值為 na 時視為成立（兩種變體：3fea8k4Z 18 → 100 %，但 7kbjZ4he、AcsNIzBt、yTiTmBLU、IWsVZZLF 退步；TV 手冊亦說明 position_avg_price 無持倉時為 na）。
- 盤中週期也推斷為較粗週期（4wG41fcR 100 → 0 %）。
- 以成交價計算數量、poc 無滑價、H2 帳本消耗等（先前已否決）。

### 剩餘未吻合交易分類（對齊集，共 13,458 筆未完全吻合）

| 類別 | 策略數 | 未吻合交易 | 佔比 | 主要策略（未吻合筆數） |
|---|---|---|---|---|
| 資料源（feed） | 31 | 6,102 | 45 % | 4U5EsPrp 1878（TV 的 BINANCE:BTCUSD 與 Binance 各 BTC 交易對、Binance.US、幣本位、FDUSD/TUSD/DAI 皆不符）、NkYyPLoS 423、X0F9OE4L 159、kbYTJ8V2 300、EcEYc8ap 167、EHnZGhY5 27、LtxxDc94 17（Coinbase 早期歷史）、AcsNIzBt 349、6TTej4aZ 100（匯率）、97S8QHLT 343（永續合約報價差 ±1 tick）、A5WfhJfe 223（TV 有上市前歷史）、gqaZYhUN 333；近似高但完全低的數量漂移群（bKaDsgIz 228、7kbjZ4he 174、PGMAHksx 163、5fFW7vOH 154、GoeqO1ev 135、0rVYn2c4 123、YdPN7mVe 109、KHBR2H0R 92、IWsVZZLF 83：時間 100 %，K 棒高低點微差使 ATR／停損差幾分錢，經 bKaDsgIz 驗證）、9qFCuXqF／7hTZJcdY（2017 Binance 開盤價） |
| 引擎（engine） | 39 | 3,170 | 24 % | ABkXz6BY 1274（網格 FIFO：同一 id 有兩筆帳本進場時 TV 只平 33.595，帳本模型平 67.19，規則未明）、ATF5bdhc 340、9pHwOZsM 232、69ZFfJ5L 194（每次執行結果不穩）、AbWGtK83 192、8ltrS3Yg 124、6I0p6rPM 98（FIFO 下的 exit 未實作）、3VLM19TH 97、3E33waKe 95、6hnGTVTM 86、3fea8k4Z 85（crossover 前值 na，見上）、6MsOzaoy 72、d117dN6D 60，其餘 26 個策略各 ≤ 38 筆 |
| 區間／輸入（window） | 12 | 2,153 | 16 % | YjZcxrSY 605、NMag7dki 150、2m81w52Q 246（報表輸入屬於另一支腳本：11/0、29/2、2/0 個輸入標題在原始碼找不到）、800ndgbX 39（同類，14/6）、2lReWXAY 131（我們 0 筆）、ABYnIcdl 112、ZmAd0aMi 84（2011 歷史）、（更新：byjop8YP、QCkIgf3z 在「最後一段 low/high→close 先於收盤執行」修正後時間吻合 99.7–100 %，剩數量差異，改列 engine）、1ZzK4sYH 80（標示 5m，但 160 筆成交全在整點；1h 也只有 7.5 % 時間吻合）、0BcdTWoV 56、9eAe3a0B 6 |
| 商品（symbol） | 9 | 1,322 | 10 % | AR2MUnwH 440、1BJZkv2N 199（黃金，XAUUSDT 不符）、5f6Y0HS9 156、Y41VPgEV 105（時間已吻合、報價來自不同交易所）、0moOi6G5 123、8iyycJbD 104、EbAcK7HY 72（3391 個交易對皆無符合）、B3Ey5I4g 102（未驗證）、2EEuy0st 21 |
| 無資料／執行錯誤 | 5 | 711 | 5 % | 57G5qtkg 401（CRYPTOCAP:OTHERS.D）、3F1KQb6D 204（CRYPTOCAP:TOTAL）、B0skL3uT 40（BITMEX:BVOL7D，403）、NEl8zZ7c 16（renko，且標示錯誤）、Ejwf4uTG 50（COINBASE:SLRZ2026 無資料） |

四個執行錯誤都是缺少免費的指數／renko 資料，不是轉譯器錯誤，因此未修改（未以近似資料替代以免過度擬合）。

## 第 4 批（v3_6c0346dc，50 個 BTC/ETH 策略；只計這 50 個）

- 轉譯成功 47/50（94 %），執行成功 47/50（94 %）；交易 100 % 吻合 19/50；訊號對齊 ≥ 90 % 38/50。
- 訊號對齊率（signal alignment）= TV 已平倉交易中，我們在同一根進場 K 棒、同方向也有進場的比例（多重集合比對，不看出場、價格、數量）。

| 執行 | 轉譯 | 執行成功 | TV 交易數（可執行者） | 訊號 % | 時間 % | 完全吻合 % | 近似吻合 % | 100 % | 近似 ≥ 98 % | 訊號 ≥ 90 % |
|---|---|---|---|---|---|---|---|---|---|---|
| 首次 | 46 | 46 | 10,532 | 85.6 | 75.7 | 38.6 | 48.0 | 17 | 21 | 34 |
| 批次報告 | 47 | 47 | 10,731 | 95.1 | 94.8 | 50.8 | 65.6 | 19 | 25 | 38 |
| 引擎第二輪 | 47 | 47 | 10,731 | 95.1 | 94.8 | 52.6 | 67.3 | 19 | 25 | 38 |

- 3 個失敗：7iXGREAx（引用 TradingView/ZigZag/7 函式庫，無原始碼，轉譯失敗）；OvE4qQgh、bOcHnaiQ（需多年 1 分 K 低週期資料，下載未完成即逾時）。
- 未吻合交易依原因（引擎第二輪後）：feed 8 支／2,587 筆（48 %）、engine 14 支／2,131 筆（39 %）、no-data 4 支／407 筆（8 %）、window 2 支／253 筆（5 %）、symbol 1 支／34 筆（1 %）。詳見 REPORT_batch4.md。
- 數量偏差查核：用 TV 自己的權益（由其交易清單累加）配上我們的 K 棒收盤價與下單公式，wZaUyI1j 1336/1348、lGXPh60w 523/523、aVzNdTMg 1306/1346、gIm9xHJ1 632/632 筆的數量與 TV 完全一致。剩下的數量差異是前面價格或時間差異經由權益一路傳下來的，不是下單公式的問題。wZaUyI1j、lGXPh60w 因此改列 feed（2016–19 年 Coinbase 收盤價／開盤價差 1 tick）。
- 引擎第二輪修正（9671797）：持倉中下的移動停損單，若下單那根的收盤價已越過啟動價，就從該收盤價起算並立即生效（calc_on_order_fills 除外）；若重新下單時 trail_price 有變，就從頭重新追蹤。效果：wZaUyI1j 0.1→7.9、RwdDiWV5 93.7→99.2、ybr8iE0K 94.3→98.5；對齊組 d117dN6D 97.5→100、6I0p6rPM 14.8→18.3。
- 已否決：在進場成交前或 calc_on_order_fills 下也套用上述規則（A8gB4ha7 90.7→2.3）；FIFO 下同一根被後一個 close() 取代的 close() 仍清掉自己 id 的帳（ABkXz6BY 時間 15.0→1.5、9pHwOZsM 83.6→12.4）。
- 本批修正（皆有回歸測試，對齊 126 組未退步：57.0/63.1/78.9 → 57.2/66.1/80.1 → 57.3/66.3/80.1）：U+00A0 空白、chart.*_visible_bar_time、最後一段 low/high→close 先於收盤執行、0 tick trail_offset 於啟動價成交、24x7 的 barstate.islastconfirmedhistory、aVzNdTMg 改用 Coinbase ETHUSD。

## 第 3 批差異分群（舊匯出）（時間吻合但未完全吻合的交易）

依每個策略「第一筆分歧」的種類分群，計算後續損失的交易數：
- 第一筆就時間不吻合：約 14,600 筆。主要原因是匯出沒有包含輸入參數或開關（例如 KHBR2H0R 的三個策略開關預設都是 false，ATF5bdhc 的 TV 出場名稱「TS Active」表示啟用了預設關閉的移動停損），另有商品代號標錯。
- 數量（qty）：約 1,660 筆。成因包括現金下單的滑價（已修正）、未匯出的手數設定（03HpjkVN、82iqzAE8、W67tJltC）、一次交叉近似平手漏掉一筆交易後的權益連鎖差異（AcsNIzBt），以及指標數值差（bKaDsgIz 的 ATR 部位大小）。
- 價格：約 1,500 筆。成因包括 calc_on_order_fills 下移動停損與固定停損的先後（已修正），以及 TV 早期 Binance 2017 年 K 棒開盤價和 Binance K 線不同（9qFCuXqF：TV 開盤 282.00 是零成交量的 1 分鐘 K；7hTZJcdY：TV 開盤 12276.96 是第二根 1 分鐘 K 的開盤價，無一致規則，屬於資料源差異）。
- 商品代號與成交價不符（成交價不在我們的 K 棒區間內）：10 個策略。BjLwxoH4 經 3391 個 Binance/Coinbase 交易對比對確認是 SOL（0 → 78.3 %）；1BJZkv2N 是黃金，但 Binance XAUUSDT.P 價差約 3，不採用；5f6Y0HS9、2EEuy0st 候選不唯一。

## 由匯出證據歸納出的 TV 行為（已實作並有回歸測試）

- 數量依商品最小單位向下取整；依「成交價 ± 滑價」計算部位大小；整數股商品自動推斷 10^k 手數步長。
- 價格向遠離市場方向對齊 tick；停損、移動停損成交也套用滑價；trail_offset 截斷為整數 tick。
- 出場委託依建立順序保留數量，較晚的全額出場不再分配數量；出場註解依成交種類選擇。
- 追繳保證金（margin call）：判斷用原始路徑價格，成交價再對部位方向加滑價；強平量 ×4 公式，覆蓋量為 0 時至少 max(1, 步長)；資金不足的進場被拒絕。
- `strategy.*` 內建變數的歷史值（如 `strategy.position_size[1]`）每根 K 棒記錄，不受 `and`/`or` 短路影響。
- `ta.crossover` 在前一值為 na 時為 false（3fea8k4Z 是唯一反例，原因未明）。
- `request.security`：外部商品在圖表時段沒有 K 棒時沿用最後已完成的值；`ignore_invalid_symbol=true` 回傳 na；`security_lower_tf` 支援 tuple。
- 新增 matrix.*、request.footprint（回傳 na）、closedtrades/opentrades 回撤與漲幅百分比、margin_liquidation_price、opentrades_capital_held 等。
- **calc_on_order_fills**（依 TV 手冊）：每次成交後腳本在同一 K 棒再執行一次，非 `varip` 狀態先回復；OHLC 仍為該 K 棒最終值；此次執行下的委託在剩餘的 O→高/低→C 路徑上成交（市價單於下一個 tick）。CQU0ksVC 0.7 % → 85.6 %（近似 97.9 %）。
- **帳戶幣別換算**（依 TV 手冊）：使用「前一日」匯率；損益、權益以帳戶幣別計，部位大小以帳戶金額 ÷ 匯率換算，現金手續費為帳戶幣別。USDT→USD 用 Coinbase USDT-USD 前一 UTC 日收盤，與 TV 完全一致（pWT8wmAC 3.7 % → 89 %）；法幣用 Yahoo 匯率（近似，6TTej4aZ 近似 97 %）。
- **現金下單（strategy.cash）不扣手續費**：數量 = 金額 / 價格（4DkeA0yv 0 → 98 %）；權益百分比下單仍含 (1+手續費)。
- **部位大小的滑價只在保證金 > 0 時計入**；保證金為 0（v5 預設）時以對齊 tick 的收盤價計算（JqHBw7D3、5fFW7vOH、4b2zWsyX）。
- 驗證工具：商品 tick 取該策略最常見的價格精度；匯出週期與成交時間矛盾時由成交時間推斷圖表週期（aZu9nEeK 0 → 44 % 時間吻合）；`COINBASE:<B>USDC` 即 Coinbase `<B>-USD`（b6zu2RjR 99.7 %）；新增 Binance 幣本位合約（COIN-M）與 Coinbase INTX 永續合約資料；v6 9000 筆交易上限。
- **移動停損與固定停損在同一段價格路徑上，以先觸及的價位成交**（6hnGTVTM：空單移動停損 231.17 先於固定停損 247.61；A8gB4ha7 2.3 % → 90.7 %）。
- **現金下單即使有保證金要求也不計滑價**（JBkhGG04 v6：100 現金空單以收盤 8.07 計算，數量 12.3915；glkDiVaQ → 100 %、NoxpUsDz → 99.4 %、JBkhGG04 → 94.6 %）。
- `label.all`／`line.all`／`box.all` 等陣列，依 max_*_count 移除最舊物件；UDT 欄位預設值若引用 K 棒（例如 `float hi = high`），在 `T.new()` 時才求值；可用 `alias.method(x, ...)` 以函式形式呼叫函式庫的方法；PineCoders/Time/4 以淨室替身提供（只有 secondsToTfString，僅用於標籤文字）。
- 新增 `ask`/`bid`（na）、array.percentile_*、array.new_linefill/table/polyline、strategy.max_drawdown_percent 等；匯入路徑支援連字號（Trading-IQ/ICTlibrary）。
- 資料：Dukascopy 下載加入重試／退避、失敗不快取、平行下載；Nasdaq-100 正確代號為 `USATECHIDXUSD`；新增 Deribit DVOL、VIX 系列。

## 已嘗試但因證據不支持而放棄

- 全域 300 根暖機（TV 大多從匯出區間起點開始）。
- crossover 在 na 時視為成立（CROSS_NA）、DELTA_IST 時區假設。
- SuperTrend 參考實作的 floor_eps 擬合並非 TV 規則（TV 是依商品步長取整）。

## 剩餘差距（exact 層）

| 原因 | 策略 |
|---|---|
| 匯出未包含的輸入參數（手數 %、週期、停損類型/倍數、input.source） | 3Q75d98D、3kv64PEa、2dvhxn9p、3fea8k4Z、1ZzK4sYH、4ADPgzp5 |
| 槓桿／保證金設定未匯出 | 2FUnoCMX、JVpFeVLc |
| 第 3 批：圖表設定／輸入未匯出（百分比、本金、數量、停利、策略開關全為 false 的預設） | 03HpjkVN、82iqzAE8、W67tJltC、0moOi6G5、KHBR2H0R |
| 第 3 批：成交時間完全不吻合、交易數不同（多半為未匯出輸入，尚未逐一確認） | Y41VPgEV、YjZcxrSY、ATF5bdhc、ABkXz6BY、GoeqO1ev、9pHwOZsM、3VLM19TH、6I0p6rPM、NMag7dki、9PFTZMHy、EbAcK7HY |
| 第 3 批：匯出的商品代號與實際交易商品不符（成交價不在 K 棒區間內，真正商品未確認） | 0moOi6G5、1BJZkv2N（黃金）、2EEuy0st、5f6Y0HS9（約 0.1，可能是 TRX）、6I0p6rPM、8iyycJbD、AR2MUnwH、EbAcK7HY、Y41VPgEV |
| 第 3 批：Coinbase 日線／4H 約 1 美分的報價差異造成連鎖 | FDeprmix、7kbjZ4he、7cMV8ocF |
| 第 3 批：漏一筆交易後權益連鎖差異；Coinbase 歷史較短（BTC-USD 自 2015-07、AAVE 較晚） | AcsNIzBt、A5WfhJfe、KHBR2H0R |
| calc_on_order_fills 剩餘：追繳量差 1 步長、進場量差 0.002；6hnGTVTM 2024 年移動停損成交價與 K 棒極值不一致（資料差） | CQU0ksVC、6hnGTVTM |
| TV 早期（2017）Binance K 棒開盤價和 Binance K 線不同 | 9qFCuXqF、7hTZJcdY、82LZ3x0m |
| 資料來源差異（早期 Poloniex、Delta India、MEXC 覆蓋不足等） | 57hl5yBd、1tMfiPij、4bBrEQ7T、2uVkiLME、4qLy8AFi |
| 1 tick 報價雜訊造成的連鎖差異 | PGMAHksx、QywP0C3E、yTiTmBLU、YdPN7mVe、TgXEkOq4 |
| 一次無法解釋的、在 K 棒低點的追繳 | IWsVZZLF |
| 代號不明確（"BTC"、"RSP"） | 0BcdTWoV |
| 無資料來源：renko、CRYPTOCAP:TOTAL／OTHERS.D、BITMEX:BVOL7D | NEl8zZ7c、3F1KQb6D、57G5qtkg、B0skL3uT |

## 其他剩餘問題

- 法幣帳戶幣別換算使用 Yahoo 匯率，與 TV 的匯率來源略有差異（近似）；USDC／BUSD／FDUSD 匯率尚無免費來源。
- Dukascopy 嚴重限流（大量 503／逾時），部分黃金／外匯／指數策略暫列 no-data 或執行錯誤（1vXIDppF、llnohAze、VEPWBEmF），資料快取完成後重跑即可。
- approx 層需要與 TV 相同報價商的歷史資料才能逐筆吻合；免費來源無法完全取代。

## 淨室（clean-room）說明

語意只依據 TradingView 公開的 Pine 手冊／參考文件與這些匯出（黑箱基準）。曾有一次一般網路搜尋結果意外顯示 PineTS GitHub 片段（strategy/utils.ts，關於數量取整與滑價），未被採用；之後只直接讀取 TV 文件（本輪讀了 v6 遷移指南的 lazy evaluation 一節與 Strategies 概念頁），不做一般搜尋。機器上現在有 /workspace/PineTS，從未開啟。

事件紀錄：約 11:41 共用機器還原，遺失一個提交（e13a477）、/tmp 輔助檔與 .venv；已重建並重新提交，之後的輸出改放在 out/。
