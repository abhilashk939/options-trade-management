# Quant Options Execution Engine & Microstructure Research Framework

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://img.shields.io/badge/pytest-66%20passed-10b981.svg)](#verification--test-suite)
[![Analytics](https://img.shields.io/badge/QuantStats-0.0.86-06b6d4.svg)](#quantstats-portfolio-analytics--monte-carlo)
[![License: MIT](https://img.shields.io/badge/License-MIT-slate.svg)](LICENSE)

An event-driven **Indian Equity Index Derivatives (`NIFTY` & `SENSEX`) & Multi-Asset Execution Engine** built with Python, SmartAPI REST/L2 depth feeds, realistic Indian F&O statutory cost accounting, real-time multi-strategy forward-testing, and institutional **QuantStats + Monte Carlo portfolio attribution**.

> **Interactive Research Presentation & HTML Tearsheets:** Open [`docs/index.html`](docs/index.html) locally in any browser (or enable **GitHub Pages** on `/docs`) for the full interactive slide deck and embedded QuantStats tearsheets.

---

## 1. Engineering Highlights (Trading Infrastructure)

- **Sub-Second Signal-to-Order Execution & HTTP Keep-Alive Pooling ([`core/auth.py`](core/auth.py)):**
  - Measured cold HTTPS round-trips from cloud VPS to broker REST endpoints averaged **71.2 ms** (`19.5 ms` TCP + `52.5 ms` TLS handshake). Injecting a pooled `requests.Session` (`HTTPAdapter(pool_connections=10, pool_maxsize=10)`) eliminates per-call TLS handshakes, cutting warm API calls to **~20 ms** (`~3.5x` faster).
  - Asynchronous ingestion uses cached entity metadata (`<1 ms` queue dispatch) so event-loop RPC lookups never stall execution.
- **Order-Book Discipline: `LIMIT` Resting vs. `MARKET` Chasing ([`core/order_engine.py`](core/order_engine.py)):**
  - Enforces passive `LIMIT` placement whenever a target entry price exists (`300s` stale-order timeout + automated broker cancellation & fill reconciliation via `orderBook` polling at `0.15s` intervals), avoiding momentum spike slippage (`up to ₹9.55/contract` observed on `MARKET` chases).
- **L2 Order-Book Slippage & Statutory Indian F&O Cost Engine ([`core/market_data.py`](core/market_data.py)):**
  - Paper execution sweeps real 5-level exchange bid/ask depth (`VWAP`) plus deterministic tail-latency slippage on stop-loss flushes, deducting exact brokerage (`₹20/order`), STT (`0.15%` sell side under Budget 2026 effective Apr 1, 2026), NSE/BSE transaction fees, `18%` GST, SEBI turnover fee, and stamp duty.
- **Concurrent Multi-Policy Forward Simulator ([`core/scenario_paper_engine.py`](core/scenario_paper_engine.py)):**
  - Evaluates **4 position-management policies simultaneously** on a single shared batched live quote feed (`1.5s` poll interval to respect strict broker rate limits), recording per-trade MFE before SL (`max_price_before_sl`), `SwingHigh - 10` post-TP3 runner exits, and `15:25 IST` intraday auto square-off.
- **Strict Risk Guardrails ([`core/risk_manager.py`](core/risk_manager.py)):**
  - Enforces mandatory stop-losses, setup-regime & opening-trap filters (`09:15–10:00 IST` non-Retest rejection), lot caps, max daily loss circuit breaker, and consecutive-loss halts with atomic JSON state persistence.

---

## 2. System Architecture

```mermaid
flowchart LR
    A["Async Event Ingestion<br/>(Text / Webhook / Vision)"] --> B["Signal Parser<br/>(Midpoint Entry, SL, TP1-TP3, Setup)"]
    B --> C{"Risk & Regime Gate<br/>(Time Window, Circuit Breaker)"}
    C -- Rejected --> D["Audit Skip Log"]
    C -- Approved --> E["ScripMaster Lookup<br/>(NFO / BFO Contracts)"]
    E --> F1["Live Execution Engine<br/>(SmartAPI LIMIT + 0.15s Fill Poll)"]
    E --> F2["Concurrent Paper Engine<br/>(Scenarios 1-4 + L2 Depth Slippage)"]
    F1 --> G["Position Reconciler & EOD Square-Off"]
    F2 --> G
    G --> H["Ledger CSV / JSON + QuantStats Attribution"]
```

---

## 3. QuantStats Portfolio Analytics & Empirical Results (`Jul 24 – Dec 11, 2026`)

Analyzed **209 closed/resolved trades** (**195** triggered historical signals `Jul 24 – Dec 04` + **14** live out-of-sample real-data paper trades `Dec 07 – Dec 11`), all priced at range midpoint (`65` NIFTY / `20` SENSEX lot sizes) **net of Indian F&O brokerage & statutory taxes**.

![Equity Curve Comparison](docs/assets/equity_comparison_all_scenarios.png)

### Strategy Policies Compared (Risk-Adjusted QuantStats Metrics + 1,000-Path Monte Carlo)

| Policy | Capital Base | Net PnL (₹) | Comp. Return | Sharpe | Sortino | Calmar | Max DD | Profit Factor | Tail Ratio | PSR (%) | MC Median DD | MC 95% Worst DD | Tearsheet |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **S1: 1L Hold (TP3 or SL)** | ₹25,000 | +₹10,855 | +18.62% | 0.94 | 1.47 | 0.93 | -57.44% | 1.16 | 1.33 | 72.3% | -48.64% | -74.95% | [HTML](docs/tearsheet_scenario1_1lot_hold.html) |
| **S2: 3L Split (1-1-1)** | ₹75,000 | +₹29,852 | +29.43% | 1.19 | 1.76 | 2.38 | -38.00% | 1.21 | 0.93 | 77.1% | -35.63% | -65.03% | [HTML](docs/tearsheet_scenario2_3lot_split.html) |
| **S3: 3L Partial + Trail BE** | ₹75,000 | +₹41,015 | +46.17% | 1.49 | 2.35 | 3.65 | -43.24% | 1.27 | 1.13 | 82.6% | -36.68% | -63.07% | [HTML](docs/tearsheet_scenario3_3lot_trail_be.html) |
| **S4: 10L + Swing-10 Runner** | ₹250,000 | **+₹290,401** | **+159.99%** | **2.85** | **5.06** | **24.81** | -39.70% | 1.60 | 1.38 | **96.6%** | -32.11% | -63.02% | [HTML](docs/tearsheet_scenario4_10lot_swing.html) |
| **S3 Filtered (`Retest + Cont.`)** | ₹75,000 | **+₹55,001** | **+89.21%** | **2.64** | **4.75** | **18.61** | **-21.01%** | **1.75** | **2.23** | **95.6%** | **-22.88%** | **-43.73%** | [HTML](docs/tearsheet_scenario3_filtered_alpha.html) |

### Out-of-Sample Live Paper Validation (`Dec 07 – Dec 11, 2026` | Real SmartAPI Quotes, Preliminary `n=14`)
- **Signals Evaluated:** `15` signals → `14` filled (`1` `LIMIT` entry timed out unfilled at **₹0 loss** after market spiked past limit).
- **S1 (1L Hold):** `3/14` wins (`21.4%`) → **`-₹2,147.52`** net *(3 trades hit TP1 & TP2 before reversing to initial SL)*.
- **S2 (3L 1-1-1):** `6/14` wins (`42.9%`) → **`+₹7,558.33`** net.
- **S3 (3L Partial + Trail BE):** `9/14` wins (`64.3%`) → **`+₹6,544.91`** net.
- **S4 (10L Swing-10):** `9/14` wins (`64.3%`) → **`+₹33,263.65`** net (`SwingHigh - 10` captured extended runners on Dec 07 & Dec 11).
- **Single-Trade Sensitivity (`Dec 10 NIFTY 25900 PE`):** Reached TP1 (`₹159`) + TP2 (`₹174`), dipped to hit S3's break-even trail (`+₹674.80`), then rallied to TP3 (`₹194`) where S2 netted `+₹6,366.67` (`₹5,691.87` spread). Excluding that single trade, S3 led S2 by `+₹4,678.45` across the other 13 trades (overall `n = 14` sample remains exploratory, `p = 0.25`).

---

## 4. Key Research Findings (Why Honest Negative Attribution Matters)

| Scenario 3 (3-Lot Partial + Trail BE) Snapshot | 1,000-Path Monte Carlo |
|---|---|
| ![Snapshot](docs/assets/scenario3_snapshot.png) | ![Monte Carlo](docs/assets/scenario3_montecarlo.png) |

1. **Regime & Setup Filtering Halved Drawdown (`-43.24%` → `-21.01%`):**
   - Across all `195` historical trades under Scenario 3 (`+₹34,469.61` historical net; plus `+₹6,544.91` Dec 7–11 paper = **`+₹41,014.52`** combined), **`Retest` (`81` trades: `+₹33,709.68`)**, **`Continuation` (`6`: `+₹18,563.88`)**, and **`Unknown` (`1` early `MIDCPNIFTY` trade: `+₹1,879.55`)** produced positive returns, whereas **`Reversal` (`87`: `-₹13,983.16`, especially `<10:00 AM`)** and **`Breakout` (`20`: `-₹5,700.34`)** eroded returns. Restricting Scenario 3 strictly to `Retest + Continuation` raised Sharpe from **1.49 → 2.64**, Profit Factor from **1.27 → 1.75**, and Probabilistic Sharpe Ratio to **95.6%** *(treat as an in-sample frozen hypothesis pending 50–100+ prospective out-of-sample trades)*.
2. **Exit Policy Dominates Signal Selection (Volatility Drag vs. Break-Even Trailing):**
   - With `115.6%` annualized volatility in S1 (`₹25k` capital), geometric compounded return (`+18.6%`) trailed simple additive ROI (`+43.4%`) heavily due to **volatility drag**. Partial profit booking + break-even trailing (`S3`) lifted daily win consistency (`51.6%`) and cut Ulcer Index by ~30.7% (`S1 0.332` → `S3 0.230`; `S3 Filtered 0.077`).
   - *Historical Data Limitation:* Discrete historical signal logs (`02_All_Trades_Master.csv`) record milestone hits (`TP1`/`TP2`/`TP3`/`SL`) without full 1-minute intra-trade tick ordering, so break-even retracements *between* TP1 and TP2/TP3 are only directly observed in the live `1.5s`-tick Dec 7–11 engine and the Nov 23 1-minute exchange-candle replay (where `45` historical SL rows also never traded cleanly above entry midpoint).
3. **Intraday Credit Spread Hypothesis Rejected (`-₹9,396.80` Net over 31 Days @ `0.1%` baseline):**
   - Tested `200-pt NIFTY / 500-pt SENSEX` intraday Credit Spreads (`55%` credit TP / `100%` SL) calibrated against 1-minute Spot OHLC + IV across `30` signals under the pre-Apr 2026 `0.1%` STT baseline: `67%` closed at EOD without reaching 55% decay, while 4-leg transaction costs (`₹3,548.55`, even steeper at `0.15%` STT) and asymmetric SL risk produced negative net expectancy. Documented and discarded before committing capital.

---

## 5. Repository Layout

```text
├── core/
│   ├── auth.py                  # SmartAPI authentication + persistent HTTP keep-alive Session pooling
│   ├── market_data.py           # Read-only quote service, L2 VWAP slippage model & F&O charges
│   ├── order_engine.py          # LiveOrderEngine (LIMIT + 0.15s fill poll) & PaperOrderEngine
│   ├── scenario_paper_engine.py # Concurrent 4-policy forward simulator + JSON/CSV ledger
│   ├── parser.py                # Regex/NLP signal parser (midpoint range, setup tagging)
│   ├── risk_manager.py          # Setup/time filters, lot sizing, daily drawdown circuit breaker
│   ├── scrip_master.py          # In-memory NSE/BSE option token & expiry resolver (160k+ contracts)
│   ├── crypto_engine.py         # CCXT L2 crypto orderbook simulator
│   └── crypto_vision.py         # Multimodal chart signal extraction module
├── web/                         # FastAPI + WebSocket real-time desk UI & /settings portal
├── research/
│   └── generate_quantstats_reports.py  # Reproduces all HTML tearsheets, PNGs & Monte Carlo metrics
├── data/sample_results/         # Sanitized Jul–Dec backtest & Dec 7–11 forward paper CSVs
├── docs/                        # Interactive HTML presentation (docs/index.html) + QuantStats tearsheets
└── tests/                       # 66 unit & integration tests (mocked broker, L2 slippage, LIMIT & Scenarios)
```

---

## 6. Verification & Test Suite

Reproduce all automated tests and QuantStats research artifacts locally:

```bash
pip install -r requirements.txt
python -m pytest tests -q          # 66 passed (offline/deterministic mocks)
python research/generate_quantstats_reports.py
```

*Disclaimer: This repository is a quantitative systems & execution microstructure research showcase. Included historical and paper-trading results reflect simulated fills under modelled L2 slippage and Indian statutory fees; no advisory or financial advice is offered.*
