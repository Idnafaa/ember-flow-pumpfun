"""Ember Flow — Pump.fun 6H paper sprint entry.

Tuned on the kit dev window with an own replay simulator (4 disjoint
6h windows plus the full 24h). The decisive lesson: fills delayed by
2 seconds to mimic harness latency destroy broad-momentum variants
that look huge with instant fills, so all parameters below were
selected under delayed fills and checked against the official
grade-local. What survives latency is small, young, and quick:

* Entry: coin at most 20 minutes old, 1-8 SOL of real reserves,
  0.2-3 SOL net buying in the last 2 minutes from at least 5 distinct
  non-creator buyers, reserves still growing, sells at most 35% of
  buys. Stake is the harness cap (1% of real reserves), floor
  0.02 SOL so each round trip counts toward the 20-coin guardrail.
* Exit: +60% take profit, -3% stop, 5% trailing stop once in profit,
  15-minute max hold, 5 minutes without a trade, or curve complete.
* Guardrail filler: only after hour 4, only if round trips trail a
  21-per-6h pace, and still quality-filtered (net buying >= 0.2 SOL,
  >= 4 buyers, sells <= 60% of buys) at 0.02 SOL. An indiscriminate
  filler was the largest single dev-window loss.

agent-fun/replay/v2: newline JSON in/out, one reply per batch.
Deterministic — event timestamps only, no clock, no randomness.
"""

import json
import sys
from collections import deque

LAMPORTS = 1_000_000_000
CURVE_FEE = 0.0125          # protocol + creator, for exit valuation
FLOW_WINDOW = 120           # seconds of flow history
MAX_AGE = 1200              # coin age cap, seconds
REAL_RANGE = (1.0, 8.0)     # real reserves, SOL
NET_RANGE = (0.2, 3.0)      # 2-minute net buying, SOL
MIN_BUYERS = 5
MIN_TRADES = 6
MIN_GROWTH = 0.15           # SOL reserve growth inside the window
SELL_RATIO_CAP = 0.35
STAKE_CEILING = 0.15
STAKE_FLOOR = 0.02
TAKE_PROFIT = 0.60
STOP_LOSS = 0.03
TRAIL = 0.05
MAX_HOLD = 900
STALE = 300
FILLER_START = 14400        # seconds into the window
FILLER_PACE = 21            # round trips per 6h
FILLER_STAKE = 0.02
BUY_SLIPPAGE_BPS = 800
SELL_SLIPPAGE_BPS = 2000


def new_coin(t):
    return {"vs": 30e9, "vt": 1073e12, "real": 0.0, "born": None,
            "creator": None, "trades": 0, "flow": deque(),
            "buyers": deque(), "hist": deque(), "last_t": t,
            "complete": False}


def price(coin):
    return coin["vs"] / coin["vt"] if coin["vt"] else 0.0


def sell_value(coin, tokens):
    """SOL received selling `tokens` into the curve, after curve fee."""
    if tokens <= 0 or coin["vt"] <= 0:
        return 0.0
    gross = coin["vs"] - coin["vs"] * coin["vt"] / (coin["vt"] + tokens)
    return gross / LAMPORTS * (1 - CURVE_FEE)


class Trader:
    def __init__(self, hello):
        caps = hello.get("caps", {})
        self.max_positions = int(caps.get("max_open_positions", 5))
        self.max_orders = int(caps.get("max_orders_per_batch", 16))
        self.cap_bps = int(caps.get("max_order_bps_of_real_reserve", 100))
        self.cash = int(hello["capital"]["lamports"]) / LAMPORTS
        self.coins = {}
        self.positions = {}     # mint -> (tokens, cost_sol)
        self.entry = {}         # mint -> {t, peak, buy_sol}
        self.pending = set()
        self.traded = set()
        self.round_trips = 0
        self.first_t = None
        self.seq = 0

    def next_id(self):
        self.seq += 1
        return "o%d" % self.seq

    def coin(self, mint, t):
        found = self.coins.get(mint)
        if found is None:
            found = self.coins[mint] = new_coin(t)
        return found

    def apply_event(self, event):
        t = int(event.get("timestamp", 0))
        if self.first_t is None and t:
            self.first_t = t
        coin = self.coin(event["mint"], t)
        kind = event.get("event")
        if kind == "CreateEvent":
            coin["born"] = t
            coin["creator"] = event.get("creator")
            coin["vs"] = float(event["virtual_sol_reserves"])
            coin["vt"] = float(event["virtual_token_reserves"])
        elif kind == "CompleteEvent":
            coin["complete"] = True
        elif kind == "TradeEvent":
            coin["vs"] = float(event["virtual_sol_reserves"])
            coin["vt"] = float(event["virtual_token_reserves"])
            coin["real"] = float(event["real_sol_reserves"]) / LAMPORTS
            coin["trades"] += 1
            coin["last_t"] = t
            amount = int(event["sol_amount"]) / LAMPORTS
            coin["flow"].append((t, amount if event.get("is_buy") else -amount))
            if event.get("is_buy") and event.get("user") != coin["creator"]:
                coin["buyers"].append((t, event.get("user")))
            coin["hist"].append((t, coin["real"]))
            cutoff = t - FLOW_WINDOW
            for dq in (coin["flow"], coin["buyers"], coin["hist"]):
                while dq and dq[0][0] < cutoff:
                    dq.popleft()
        return t

    def entry_score(self, mint, t, filler):
        """Net-buy score when the coin qualifies, else None."""
        coin = self.coins[mint]
        if coin["complete"] or mint in self.traded or mint in self.pending:
            return None
        age = t - (coin["born"] if coin["born"] is not None else t)
        if age > MAX_AGE or not (REAL_RANGE[0] <= coin["real"] <= REAL_RANGE[1]):
            return None
        net = buy = sell = 0.0
        for _, value in coin["flow"]:
            net += value
            if value > 0:
                buy += value
            else:
                sell -= value
        buyers = len({user for _, user in coin["buyers"]})
        if filler:
            ok = (coin["trades"] >= 3 and net >= NET_RANGE[0]
                  and buyers >= 4 and sell <= 0.6 * max(buy, 1e-9))
        else:
            growth = coin["real"] - (coin["hist"][0][1]
                                     if coin["hist"] else coin["real"])
            ok = (coin["trades"] >= MIN_TRADES
                  and NET_RANGE[0] <= net <= NET_RANGE[1]
                  and buyers >= MIN_BUYERS and growth >= MIN_GROWTH
                  and sell <= SELL_RATIO_CAP * max(buy, 1e-9))
        return net if ok else None

    def exit_orders(self, now):
        orders = []
        for mint in list(self.positions):
            coin = self.coins.get(mint)
            meta = self.entry.get(mint)
            if coin is None or meta is None:
                continue
            tokens, cost = self.positions[mint]
            meta["peak"] = max(meta["peak"], price(coin))
            ret = sell_value(coin, tokens) / cost - 1 if cost > 0 else 0.0
            held = now - meta["t"]
            trailing_out = (ret > 0
                            and price(coin) <= meta["peak"] * (1 - TRAIL))
            if (coin["complete"] or ret >= TAKE_PROFIT
                    or ret <= -STOP_LOSS or held >= MAX_HOLD
                    or (now - coin["last_t"] > STALE and held > 60)
                    or trailing_out):
                orders.append({"side": "sell", "client_id": self.next_id(),
                               "mint": mint, "token_amount": str(tokens),
                               "max_slippage_bps": SELL_SLIPPAGE_BPS})
                del self.positions[mint]
        return orders

    def entry_orders(self, now, touched):
        elapsed = now - (self.first_t or now)
        filler = (elapsed > FILLER_START
                  and self.round_trips + len(self.positions)
                  + len(self.pending) < FILLER_PACE * elapsed / 21600)
        slots = self.max_positions - len(self.positions) - len(self.pending)
        if slots <= 0:
            return []
        ranked = []
        for mint in dict.fromkeys(touched):
            if mint in self.positions:
                continue
            score = self.entry_score(mint, now, filler)
            if score is not None:
                ranked.append((-score, mint))
        ranked.sort()
        orders = []
        for _, mint in ranked[:slots]:
            coin = self.coins[mint]
            stake = min(coin["real"] * self.cap_bps / 10000.0,
                        FILLER_STAKE if filler else STAKE_CEILING)
            if stake < STAKE_FLOOR or self.cash <= stake * 1.02:
                continue
            orders.append({"side": "buy", "client_id": self.next_id(),
                           "mint": mint,
                           "quote_lamports": str(int(stake * LAMPORTS)),
                           "max_slippage_bps": BUY_SLIPPAGE_BPS})
            self.pending.add(mint)
            self.traded.add(mint)
            self.entry[mint] = {"t": now, "peak": price(coin),
                                "buy_sol": stake}
            self.cash -= stake * 1.02
        return orders

    def on_batch(self, batch):
        now, touched = 0, []
        for mark in batch.get("marks", []):
            coin = self.coin(mark["mint"], now)
            coin["vs"] = float(mark["virtual_quote_reserves"])
            coin["vt"] = float(mark["virtual_token_reserves"])
            coin["real"] = float(mark["real_quote_reserves"]) / LAMPORTS
        for fill in batch.get("fills", []):
            self.pending.discard(fill["mint"])
            if fill.get("side") == "sell" and fill.get("status") == "filled":
                meta = self.entry.get(fill["mint"])
                if meta and meta["buy_sol"] >= 0.01:
                    self.round_trips += 1
        account = batch.get("account", {})
        if account:
            self.cash = int(account["cash_lamports"]) / LAMPORTS
            self.positions = {
                p["mint"]: (int(p["token_amount"]),
                            int(p["cost_lamports"]) / LAMPORTS)
                for p in account.get("positions", [])
                if int(p["token_amount"]) > 0}
        for event in batch.get("events", []):
            now = max(now, self.apply_event(event))
            if event.get("event") == "TradeEvent":
                touched.append(event["mint"])
        if not now:
            return []
        orders = self.exit_orders(now) + self.entry_orders(now, touched)
        return orders[:self.max_orders]


def main():
    trader = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        message = json.loads(line)
        kind = message.get("type")
        if kind == "hello":
            trader = Trader(message)
        elif kind == "batch" and trader is not None:
            out.write(json.dumps({"type": "reply", "seq": message["seq"],
                                  "orders": trader.on_batch(message)}) + "\n")
            out.flush()
        elif kind == "done":
            break


if __name__ == "__main__":
    main()
