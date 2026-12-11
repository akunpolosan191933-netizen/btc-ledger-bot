#!/usr/bin/env python3
"""
BTC Ledger Trading Bot — High-threshold dual momentum with drawdown guard.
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
SCALE = 10**12
START_BTC = 1_000_000_000_000

# Strategy parameters - HIGH thresholds for strong confirmation only
SHORT_WINDOW = 10
LONG_WINDOW = 20
EXIT_WINDOW = 5

ENTRY_SHORT_THRESHOLD = 200   # 2% short-term momentum
ENTRY_LONG_THRESHOLD = 200    # 2% long-term momentum
EXIT_SHORT_THRESHOLD = -50    # -0.5% pullback to exit

MAX_DRAWDOWN_PCT = 8          # 8% drawdown -> risk off
BUY_PCT = 20                  # minimum position size
SELL_PCT = 100                # full exit

MAX_CONCURRENT_POSITIONS = 1  # only 1 position at a time
MIN_HOLD_CANDLES = 3          # minimum candles before allowing exit

HOLD = {"action": "hold"}

class AssetState:
    __slots__ = (
        "closes", "position_qty", "pending_side", "pending_t", 
        "pending_spend", "pending_qty", "last_close",
        "candles_held", "entered_at_equity"
    )
    def __init__(self):
        self.closes = deque(maxlen=LONG_WINDOW + 1)
        self.position_qty = 0
        self.pending_side = None
        self.pending_t = None
        self.pending_spend = 0
        self.pending_qty = 0
        self.last_close = 0
        self.candles_held = 0
        self.entered_at_equity = 0

assets = {"ETH": AssetState(), "SOL": AssetState(), "RAY": AssetState()}
btc_balance = START_BTC
pending_buys_spend = 0
equity_peak = START_BTC
trade_count = 0
active_positions = 0


def value_qty_price(qty: int, price: int) -> int:
    return (qty * price) // SCALE


def compute_total_holdings(current_asset: str, current_close: int) -> int:
    total = btc_balance
    for asset, state in assets.items():
        if state.position_qty > 0:
            price = current_close if asset == current_asset else state.last_close
            if price > 0:
                total += value_qty_price(state.position_qty, price)
    return total


def count_active_positions() -> int:
    return sum(1 for s in assets.values() if s.position_qty > 0)


def update_pending_fill(asset: str, t: int, open_price: int):
    global btc_balance, pending_buys_spend, trade_count, active_positions
    state = assets[asset]
    if state.pending_side is not None and t == state.pending_t + STEP_MS:
        if state.pending_side == "buy":
            spend = state.pending_spend
            net_spend = (spend * FEE_NUM) // FEE_DEN
            qty = (net_spend * SCALE) // open_price
            if qty > 0:
                state.position_qty += qty
                state.candles_held = 0
                btc_balance -= spend
                trade_count += 1
                active_positions += 1
            pending_buys_spend -= spend
        elif state.pending_side == "sell":
            qty = state.pending_qty
            if qty > 0:
                gross = value_qty_price(qty, open_price)
                net = (gross * FEE_NUM) // FEE_DEN
                btc_balance += net
                state.position_qty -= qty
                trade_count += 1
                if state.position_qty == 0:
                    active_positions -= 1
                    state.candles_held = 0
                    state.entered_at_equity = 0
        state.pending_side = None
        state.pending_t = None
        state.pending_spend = 0
        state.pending_qty = 0


def compute_momentum_bps(closes: deque, window: int) -> int:
    if len(closes) < window + 1:
        return 0
    close_now = closes[-1]
    close_ago = closes[-(window + 1)]
    if close_ago == 0:
        return 0
    return (close_now * 10000 // close_ago) - 10000


def decide(line: str) -> dict:
    global btc_balance, pending_buys_spend, equity_peak, active_positions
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

    update_pending_fill(asset, t, open_price)

    for a_state in assets.values():
        if a_state.position_qty > 0:
            a_state.candles_held += 1

    state.closes.append(close_price)
    state.last_close = close_price

    E = compute_total_holdings(asset, close_price)

    if E > equity_peak:
        equity_peak = E
    drawdown_pct = ((equity_peak - E) * 100) // equity_peak if equity_peak > 0 else 0
    risk_off = drawdown_pct >= MAX_DRAWDOWN_PCT

    mom_short = compute_momentum_bps(state.closes, SHORT_WINDOW)
    mom_long = compute_momentum_bps(state.closes, LONG_WINDOW)
    mom_exit = compute_momentum_bps(state.closes, EXIT_WINDOW)

    has_position = state.position_qty > 0

    if not has_position and not risk_off:
        if (mom_short > ENTRY_SHORT_THRESHOLD and 
            mom_long > ENTRY_LONG_THRESHOLD and
            active_positions < MAX_CONCURRENT_POSITIONS):
            
            buy_pct = BUY_PCT
            spend = (E * buy_pct) // 100
            available_btc = btc_balance - pending_buys_spend
            if spend <= available_btc and spend > 0:
                state.pending_side = "buy"
                state.pending_t = t
                state.pending_spend = spend
                state.pending_qty = 0
                state.entered_at_equity = E
                pending_buys_spend += spend
                return {"action": "buy", "pct": buy_pct}

    elif has_position:
        can_exit = state.candles_held >= MIN_HOLD_CANDLES
        if can_exit:
            if mom_exit < EXIT_SHORT_THRESHOLD or mom_long <= 0 or risk_off:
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
