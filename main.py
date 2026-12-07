# BTC Ledger trend bot (agent-fun/btc-ledger/v1, Python 3.13, standard library only)
#
# A slow, selective trend follower on ETH, SOL and RAY quoted in BTC.
# It trades rarely (every trade costs 0.3%), only when the whole alt complex
# moves together, sizes 50% of total holdings per entry, exits fast when the
# move reverses, and cuts everything when its own equity falls 4% off its peak
# (the score is final BTC x (1 - worst drawdown), so capital preservation is
# half the game). See STRATEGY.md for the full description.
#
# Protocol: read one JSON candle line per line on stdin, write exactly one
# JSON decision line on stdout before reading the next, exit at EOF.
#   in:  {"asset":"ETH","t":<close ms>,"open":"…","high":"…","low":"…","close":"…","volume":"0"}
#        prices are decimal integer strings in pBTC per whole unit.
#   out: {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}
#        N a whole number 20..100 (percent of total holdings).
# Buys/sells fill at the asset's next candle open with a 0.3% fee, so the bot
# mirrors the engine: it tracks its own BTC balance, positions and pending
# orders, and only issues orders its balance can actually fill.
#
# Deterministic: no randomness, no clock, no I/O besides stdin/stdout; every
# decision is a pure function of the lines seen so far. Nothing is written to
# stderr.

import json
import math
import sys

STEP_MS = 15 * 60_000
START_PBTC = 10**12
FEE_NUM = 9970
FEE_DEN = 10000
ASSETS = ("ETH", "SOL", "RAY")

# --- strategy parameters (see STRATEGY.md for why each is what it is) ---
ENTRY_R12 = 0.010      # 12-step log return to enter
ENTRY_R24 = 0.006      # 24-step log return to enter (was 0.008: the slower
                       # filter was rejecting real rallies whose 24-step move
                       # was spread thin; the 12-step gate still screens noise)
CONFIRM_R12 = 0.010    # another asset must also clear this 12-step return
CONFIRM_N = 2          # ... at least this many assets in total
BUY_PCT = 50           # percent of total holdings per entry
EXIT_R12 = -0.020      # 12-step log return to exit
EXIT_R24 = -0.010      # 24-step log return to exit
STOP_PCT = 0.05        # sell when the close falls this far below entry close
BRAKE_PCT = 0.04       # sell everything when equity falls this far off its peak
BRAKE_COOLDOWN = 24    # steps with no new buys after a brake exit
LAST_BUY_STEP = 270    # no new buys from this step on (was 276: a position
                       # opened this late has too few steps left to earn back
                       # its 0.3% entry fee before the forced end sale)
FB_STEP = 240          # eligibility fallback: no filled trade yet by here...
FB_R12 = 0.005         # ... accept a single-asset signal this strong...
FB_STEP2 = 270         # ... or by here, this strong...
FB_R12_2 = 0.003
FB_PCT = 20            # ... at this size (a prize needs >= 1 filled trade)

HOLD = {"action": "hold"}


class Bot:
    def __init__(self):
        self.balance = START_PBTC
        self.pos = {a: 0 for a in ASSETS}       # quantities, 10^-12 units
        self.pending = {}                      # asset -> (side, amount, t)
        self.latest = {}                       # asset -> latest close (int pBTC)
        self.hist = {a: [] for a in ASSETS}    # log closes
        self.entry_close = {}                  # asset -> close at entry decision
        self.step_idx = -1
        self.last_t = None
        self.peak = START_PBTC
        self.braked_until = -1
        self.fills = 0

    # --- mirror of the engine's fill rules ---
    def _apply_fill(self, line):
        asset, t = line["asset"], line["t"]
        pend = self.pending.get(asset)
        if pend is None:
            return
        side, amount, t_decided = pend
        if t != t_decided + STEP_MS:
            # No candle at the next step: the order was rejected, nothing changed.
            del self.pending[asset]
            return
        open_ = int(line["open"])
        if side == "buy":
            qty = (amount * FEE_NUM // FEE_DEN) * 10**12 // open_
            if qty:
                self.balance -= amount
                self.pos[asset] += qty
                self.fills += 1
        else:
            proceeds = (amount * open_ // 10**12) * FEE_NUM // FEE_DEN
            self.balance += proceeds
            self.pos[asset] -= amount
            self.fills += 1
        del self.pending[asset]

    def _equity(self):
        e = self.balance
        for a, q in self.pos.items():
            if q and a in self.latest:
                e += q * self.latest[a] // 10**12
        return e

    def _rets(self, asset):
        h = self.hist[asset]
        r12 = h[-1] - h[-13] if len(h) >= 13 else None
        r24 = h[-1] - h[-25] if len(h) >= 25 else None
        return r12, r24

    def _order(self, asset, side, pct_or_qty, t):
        """Record an order the balance can fill; returns its decision dict."""
        if side == "buy":
            spend = self._equity() * pct_or_qty // 100
            reserved = sum(am for (s, am, _) in self.pending.values() if s == "buy")
            if spend <= 0 or spend > self.balance - reserved:
                return HOLD
            self.pending[asset] = ("buy", spend, t)
            self.entry_close[asset] = int(self.latest[asset])
            return {"action": "buy", "pct": pct_or_qty}
        qty = min(pct_or_qty, self.pos[asset])
        if qty <= 0:
            return HOLD
        self.pending[asset] = ("sell", qty, t)
        return {"action": "sell", "pct": 100}

    def decide(self, line):
        asset, t = line["asset"], line["t"]
        if t != self.last_t:
            self.step_idx += 1
            self.last_t = t
        self._apply_fill(line)
        close = int(line["close"])
        self.latest[asset] = close
        self.hist[asset].append(math.log(close))
        equity = self._equity()
        if equity > self.peak:
            self.peak = equity
        # Drawdown brake: cut everything, then sit out for a while.
        if equity < self.peak * (1 - BRAKE_PCT):
            if self.pos[asset] > 0 and asset not in self.pending:
                self.braked_until = self.step_idx + BRAKE_COOLDOWN
                return self._order(asset, "sell", self.pos[asset], t)
            return HOLD
        r12, r24 = self._rets(asset)
        if r12 is None or r24 is None:
            return HOLD
        held = self.pos[asset] > 0
        if held:
            # Stop-loss, then trend exit.
            if asset in self.entry_close and close < self.entry_close[asset] * (1 - STOP_PCT):
                if asset not in self.pending:
                    return self._order(asset, "sell", self.pos[asset], t)
                return HOLD
            if r12 < EXIT_R12 or r24 < EXIT_R24:
                if asset not in self.pending:
                    return self._order(asset, "sell", self.pos[asset], t)
            return HOLD
        if self.step_idx >= LAST_BUY_STEP or self.step_idx < self.braked_until:
            return HOLD
        # Entry: trend + cross-asset confirmation.
        pct = None
        if r12 > ENTRY_R12 and r24 > ENTRY_R24:
            n = 0
            for other in ASSETS:
                other_r12, _ = self._rets(other)
                if other_r12 is not None and other_r12 > CONFIRM_R12:
                    n += 1
            if n >= CONFIRM_N:
                pct = BUY_PCT
        # Eligibility fallback: a prize needs at least one filled trade, so in
        # a window with no real signal yet, take a small single-asset probe
        # late in the window rather than finish with zero trades.
        if pct is None and self.fills == 0:
            if self.step_idx >= FB_STEP2 and r12 > FB_R12_2:
                pct = FB_PCT
            elif self.step_idx >= FB_STEP and r12 > FB_R12:
                pct = FB_PCT
        if pct is None:
            return HOLD
        return self._order(asset, "buy", pct, t)


def parse(line):
    """Parse one candle line; return None when it cannot be read (answer hold)."""
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(c, dict):
        return None
    asset, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return None
    if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
            and isinstance(close, str) and close.isascii() and close.isdigit()):
        return None
    if len(open_) > 20 or len(close) > 20:
        return None
    return {"asset": asset, "t": t, "open": open_, "close": close}


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        c = parse(line)
        decision = bot.decide(c) if c is not None else HOLD
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


main()
