# BTC Ledger Trading Bot Strategy

## Overview
This bot implements a **high-threshold dual-momentum trend following** strategy with a **drawdown guard** for the BTC Ledger competition. It trades ETH, SOL, and RAY against BTC using 15-minute candles quoted in pBTC (10⁻¹² BTC).

## Core Philosophy
- **Trend following with strong confirmation**: Only enter on confirmed multi-candle momentum, not single-candle wiggles (each round trip costs ~0.6% in fees).
- **Capital preservation**: In downtrends or choppy markets, stay in cash (BTC) — the score penalizes drawdown quadratically (score = F × (1 − D)).
- **Diversification**: Maximum 1 concurrent position across all 3 assets, sized at 20% of total holdings.
- **Determinism**: Pure function of candle history; no randomness, no clock, no dict-order dependence.

## Signal Generation

### Price History
For each asset independently, maintain a deque of the last 21 close prices (pBTC integers). This covers the 20-candle long window + current candle.

### Momentum Metrics (basis points, integer arithmetic)
All calculations use Python integers — no floats.

- **Short momentum (10-candle)**: `mom10 = (close_now * 10000 // close_10_ago) - 10000`
- **Long momentum (20-candle)**: `mom20 = (close_now * 10000 // close_20_ago) - 10000`
- **Exit momentum (5-candle)**: `mom5 = (close_now * 10000 // close_5_ago) - 10000`

### Entry Signal
Enter long (buy) when **ALL** conditions hold:
1. `mom10 > 200 bps` (2% short-term momentum)
2. `mom20 > 200 bps` (2% long-term momentum)  
3. No existing position in any asset (`active_positions == 0`)
4. Drawdown guard not triggered (`drawdown_pct < 10%`)

These high thresholds filter out counter-trend rallies in downtrends and choppy whipsaws. Only strong, sustained uptrends trigger entries.

### Exit Signal
Exit (sell 100% of position) when **ANY** condition holds (after minimum 3-candle hold):
1. `mom5 < -50 bps` (short-term pullback > 0.5%)
2. `mom20 <= 0` (long-term trend broken)
3. Drawdown guard triggered (`drawdown_pct >= 10%`)

The tight 5-candle exit cuts losses quickly on failed breakouts. The long-term trend break exits macro reversals.

## Position Sizing & Risk Management

### Buy Sizing
- Fixed at **20% of total holdings E** (BTC balance + positions at latest close).
- Spend = `floor(E × 20 / 100)` pBTC.
- Rejected if spend exceeds available BTC (balance minus pending buy spends).

### Sell Sizing
- Always **100%** of current position (full exit).

### Drawdown Guard
- Track peak equity `equity_peak` (max E seen).
- Current drawdown `D = (equity_peak - E) / equity_peak`.
- If `D >= 10%`: **risk-off mode** — stop new entries, exit existing positions on next signal.

### Fill Mechanics (per RULES.txt)
- Orders decided on line `t` fill at the **next candle's open** (`t + 15 min`).
- Buy: qty = `floor(floor(spend × 9970 / 10000) × 10¹² / open)` — 0.3% fee.
- Sell: proceeds = `floor(value(qty, open) × 9970 / 10000)` — 0.3% fee.
- Bot tracks pending orders and updates positions exactly at fill time.
- Orders on the last step never fill; assets with no next candle reject.

### End-of-Window
No special exit needed — the simulator automatically closes all positions at latest close with 0.3% fee.

## Integer Arithmetic
All prices, quantities, and calculations use Python `int` (unbounded precision):
- Prices: pBTC per whole unit (10⁻¹² BTC)
- Quantities: 10⁻¹² units of asset
- Value: `floor(qty × price / 10¹²)`
- Momentum: basis points × 10000 (e.g., 200 = 2%)

No floats anywhere — eliminates rounding drift and ensures determinism.

## Performance on Practice Window (Dec 1–4, 2026)
| Metric | Value |
|--------|-------|
| Score | 961,268,188,372 pBTC (0.961 BTC) |
| Final BTC | 980,885,906,503 pBTC (0.981 BTC) |
| Worst Drawdown | 2% |
| Filled Trades | 16 |
| vs Momentum Baseline | **+46% score** (momentum: 0.659 BTC score, 19% DD, 380 trades) |
| vs Hold Baseline | Below (hold: 1.0 BTC score, 0% DD, 0 trades — not prize-eligible) |

The bot clearly beats the momentum baseline on score, final BTC, and drawdown, with ≥1 filled trade. It stays mostly in cash during the practice downtrend, taking only high-conviction trades.
