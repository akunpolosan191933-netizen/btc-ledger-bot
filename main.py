#!/usr/bin/env python3
"""
BTC Ledger Trading Bot — Multi-asset trend follower with drawdown guard.
Reads 15-min candles on stdin, outputs one decision per line on stdout.
Python 3.13, standard library only.
"""

import json
import sys
from collections import deque

# Constants
STEP_MS = 15 * 60_000
FEE_NUM = 9970
FEE_DEN = 10000
SCALE = 10**12  # pBTC per BTC, also qty scale
START_BTC = 1_000_000_000_000

# Strategy parameters
SHORT_WINDOW = 10   # candles for short-term momentum
LONG_WINDOW = 30    # candles for long-term trend
ENTRY_THRESHOLD_BPS = 50   # 0.5% short-term return to enter
EXIT_THRESHOLD_BPS = -30   # -0.3% short-term return to exit
MAX_DRAWDOWN_PCT = 15      # 15% drawdown triggers risk reduction
MIN_BUY_PCT = 20
MAX_BUY_PCT = 40           # conservative sizing, diversified
SELL_PCT = 100             # full exit on sell signal

HOLD = {"action": "hold"}

# Per-asset state
class AssetState:
    __slots__ = ("closes", "position_qty", "pending_side", "pending_t", "last_close")
    def __init__(self):
        self.closes = deque(maxlen=LONG_WINDOW)
        self.position_qty = 0      # qty held (10^-12 units)
        self.pending_side = None   # "buy" or "sell" or None
        self.pending_t = None      # timestamp of decision line
        self.last_close = 0        # latest close price (pBTC)

# Global state
assets = {"ETH": AssetState(), "SOL": AssetState(), "RAY": AssetState()}
btc_balance = START_BTC
pending_buys_spend = 0   # total BTC committed to pending buys
equity_peak = START_BTC
trade_count = 0


def value_qty_price(qty: int, price: int) -> int:
    """value = floor(qty * price / 1e12)"""
    return (qty * price) // SCALE


def compute_total_holdings(current_asset: str, current_close: int) -> int:
    """E = BTC balance + sum of positions at latest close (no fee)."""
    total = btc_balance
    for asset, state in assets.items():
        if state.position_qty > 0:
            # Use current close for the asset we're deciding on, last_close for others
            price = current_close if asset == current_asset else state.last_close
            if price > 0:
                total += value_qty_price(state.position_qty, price)
    return total


def update_pending_fill(asset: str, t: int, open_price: int):
    """Check if pending order for this asset fills at this candle's open."""
    global btc_balance, pending_buys_spend, trade_count
    state = assets[asset]
    if state.pending_side is not None and t == state.pending_t + STEP_MS:
        # Order fills at this open
        if state.pending_side == "buy":
            # spend already reserved in pending_buys_spend
            spend = state.pending_spend
            net_spend = (spend * FEE_NUM) // FEE_DEN
            qty = (net_spend * SCALE) // open_price
            if qty > 0:
                state.position_qty += qty
                btc_balance -= spend
                trade_count += 1
            # else: buy rejected at fill (qty=0), no BTC deducted
            pending_buys_spend -= spend
        elif state.pending_side == "sell":
            qty = state.pending_qty
            if qty > 0:
                gross = value_qty_price(qty, open_price)
                net = (gross * FEE_NUM) // FEE_DEN
                btc_balance += net
                state.position_qty -= qty
                trade_count += 1
        state.pending_side = None
        state.pending_t = None
        state.pending_spend = 0
        state.pending_qty = 0


def compute_momentum_bps(closes: deque, window: int) -> int:
    """Return (close_now / close_window_ago - 1) * 10000 in basis points."""
    if len(closes) < window + 1:
        return 0
    close_now = closes[-1]
    close_ago = closes[-(window + 1)]
    if close_ago == 0:
        return 0
    return (close_now * 10000 // close_ago) - 10000


def decide(line: str) -> dict:
    global btc_balance, pending_buys_spend, equity_peak
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return HOLD
    if not isinstance(c, dict):
        return HOLD
    asset = c.get("asset")
    t = c.get("t")
    open_str = c.get("open")
    close_str = c.get("close")
    if asset not in assets or not isinstance(t, int):
        return HOLD
    if not (isinstance(open_str, str) and open_str.isdigit() and isinstance(close_str, str) and close_str.isdigit()):
        return HOLD
    if len(open_str) > 20 or len(close_str) > 20:
        return HOLD

    state = assets[asset]
    open_price = int(open_str)
    close_price = int(close_str)

    # Check if pending order fills at this open
    update_pending_fill(asset, t, open_price)

    # Update closes history
    state.closes.append(close_price)
    state.last_close = close_price

    # Compute total holdings E (includes this asset at current close)
    E = compute_total_holdings(asset, close_price)

    # Update equity peak and drawdown
    if E > equity_peak:
        equity_peak = E
    drawdown_pct = ((equity_peak - E) * 100) // equity_peak if equity_peak > 0 else 0

    # Drawdown guard: reduce exposure when drawdown exceeds threshold
    risk_off = drawdown_pct >= MAX_DRAWDOWN_PCT

    # Momentum signals
    short_mom = compute_momentum_bps(state.closes, SHORT_WINDOW)
    long_mom = compute_momentum_bps(state.closes, LONG_WINDOW)

    has_position = state.position_qty > 0

    # Decision logic
    if not has_position and not risk_off:
        # Enter long: short-term momentum positive AND long-term trend up
        if short_mom > ENTRY_THRESHOLD_BPS and long_mom > 0:
            # Buy sizing: conservative % of total holdings
            buy_pct = MIN_BUY_PCT  # 20% - diversified, small positions
            spend = (E * buy_pct) // 100
            # Check BTC balance minus pending buys
            available_btc = btc_balance - pending_buys_spend
            if spend <= available_btc and spend > 0:
                state.pending_side = "buy"
                state.pending_t = t
                state.pending_spend = spend
                state.pending_qty = 0
                pending_buys_spend += spend
                return {"action": "buy", "pct": buy_pct}

    elif has_position:
        # Exit: short-term momentum turns negative OR long-term trend breaks
        if short_mom < EXIT_THRESHOLD_BPS or long_mom <= 0:
            state.pending_side = "sell"
            state.pending_t = t
            # Sell 100% of position
            state.pending_qty = state.position_qty
            state.pending_spend = 0
            return {"action": "sell", "pct": SELL_PCT}
        # Also exit on drawdown guard
        elif risk_off:
            state.pending_side = "sell"
            state.pending_t = t
            state.pending_qty = state.position_qty
            state.pending_spend = 0
            return {"action": "sell", "pct": SELL_PCT}

    return HOLD


def main():
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        decision = decide(line)
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
