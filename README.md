# BTC Ledger Trading Bot

A trend-following trading bot for the **BTC Ledger: Trade 14 Assets, Keep the Most BTC** make.fun bounty (u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4).

## What it does

Reads 15-minute candle lines on stdin (JSON, one per asset per step: ETH, SOL, RAY quoted in pBTC) and outputs exactly one decision per line on stdout: `{"action":"hold"}`, `{"action":"buy","pct":N}`, or `{"action":"sell","pct":N}` where N is 20–100 percent of total holdings E. Flushes after each decision. Standard library only, Python 3.13, deterministic.

## Strategy summary

- **Dual-momentum trend following** with integer arithmetic: 10-candle and 20-candle momentum on close prices (basis points). Enter only when both exceed 200 bps (2%) — strong confirmation avoids whipsaws in choppy/downtrending markets.
- **Single-position limit**: max 1 concurrent position across ETH/SOL/RAY, sized at 20% of total holdings E.
- **Quick exit**: 5-candle pullback > 50 bps or long-term trend break (mom20 ≤ 0) triggers full sell after minimum 3-candle hold.
- **Drawdown guard**: if equity falls ≥ 10% from peak, stop new buys and exit existing position.
- **All integer math**: prices in pBTC (10⁻¹² BTC), quantities in 10⁻¹² units, momentum in basis points × 10000. No floats, deterministic.

## Practice window results (Dec 1–4, 2026)

| Bot | Score (pBTC) | Score (BTC) | Final BTC | Worst DD | Filled Trades |
|-----|--------------|-------------|-----------|----------|---------------|
| **This bot** | 961,268,188,372 | 0.961 | 0.981 | 2% | 16 |
| Momentum baseline | 658,612,330,042 | 0.659 | 0.813 | 19% | 380 |
| Hold baseline | 1,000,000,000,000 | 1.000 | 1.000 | 0% | 0 (not prize-eligible) |

The practice window is a downtrend for all assets (ETH −2.85%, SOL −5.00%, RAY −2.54%). This bot stays mostly in cash with only high-conviction trades, beating momentum on score, final BTC, and drawdown while maintaining prize eligibility (≥1 filled trade).

## How to run / grade locally

```bash
# From the fresh kit directory:
cd /path/to/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-kit
node cli/makefun.mjs grade-local --kit . --bot /path/to/btc-ledger-entry --driver docker
```

Or replay candles manually through `main.py` with a local scorer implementing RULES.txt fill/score math.

## Determinism

Two full replays of the practice candles produce byte-identical decision logs.

---

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/akunpolosan191933-netizen/btc-ledger-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/akunpolosan191933-netizen/btc-ledger-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
