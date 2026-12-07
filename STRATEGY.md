# Strategy: slow, selective alt/BTC trend following

## The game

Start with 1 BTC of paper money, trade ETH, SOL and RAY against BTC on
15-minute candles, 0.3% fee per trade, every trade 20–100% of total holdings.
Score = final BTC × (1 − worst drawdown). At least one filled trade is
required, or the entry takes no prize. The final window is unseen, so the bot
is built for robustness across regimes, not fitted to one window.

## What the practice window taught us

On the practice window (Dec 1–4) all three alts rose 7–10% against BTC, but
almost all of it came in a burst in the last ~58 steps, after 36 flat hours.
The naive momentum baseline (buy 20% on every up candle, sell everything on
every down candle) scored **0.62**: it made 440 trades and paid 0.23 BTC in
fees. Buy-and-hold-everything scored 1.055 but would give it all back in a
down window. Two facts drive the design:

1. **Fees dominate.** 15-minute crypto returns are ~0.3–0.5% per step with
   slightly negative lag-1 autocorrelation: fast signals mostly trade noise.
   A bot that trades more than a handful of times bleeds out in fees.
2. **Drawdown is half the score.** A 5% drawdown costs as much as 5% of final
   BTC. Cutting losers fast matters as much as catching winners.

## Rules (per asset, state kept independently)

**Entry.** Buy when the 12-step log return exceeds +1.0% **and** the 24-step
log return exceeds +0.6% **and** at least two of the three assets clear +1.0%
on 12 steps. The 24-step bar was loosened from +0.8% after backtests showed
it was rejecting real rallies whose 24-step move was spread thin, while the
12-step gate still screens noise (rally-window mean 1.156 → 1.167, practice
unchanged). Real rallies move the whole alt complex together (correlations
0.5–0.8); a single-asset spike is usually noise — on the practice window the
noisiest asset spiked +3% in the flat half and gave it straight back.
Size is 50% of total holdings per entry, so the first two signalling assets
deploy ~100% between them; the balance cap is enforced by the bot's own
ledger, so it never issues an order the engine would reject.

**Exit.** Sell 100% when the 12-step return falls below −2.0% **or** the
24-step return below −1.0%. The exit is deliberately looser than the entry:
in backtests the tighter exits churned through pullbacks and paid the gains
away in fees (87 trades vs 117, higher mean score).

**Stop-loss.** Sell 100% if the close falls 5% below the entry close.

**Drawdown brake.** The bot tracks its own equity (balance + positions at
latest close) and its running peak. If equity falls more than 4% below peak
it sells everything held and takes no new buys for 24 steps.

**End of window.** No new buys from step 270 on: a position opened that late
would be closed by the forced end-of-window sale before it could earn its
0.3% entry fee back.

**Eligibility fallback.** A prize needs at least one filled trade. If no
trade has filled by step 240, the bot accepts a single-asset signal
(12-step return > +0.5%, no confirmation) at 20%; by step 270 it accepts
+0.3%. In quiet backtest windows this cost ~0.3% of equity and guaranteed
the trade.

## Robustness checks

The rules were chosen on the practice window and then checked on 16
synthetic windows built from it (block-bootstrap resamples, a time-reversed
window, sign-flipped "bear" windows, flat-only and rally-only windows):

- Practice window: score **1.045** (final 1.068 BTC, worst drawdown 2.1%,
  2 trades) vs hold 1.000 (0 trades, ineligible) and momentum 0.621.
- Across all 17 windows: mean score 1.044, best 1.257, worst 0.957
  (measured with the local simulator on the same 16 synthetic windows:
  block-bootstrap resamples, a time-reversed window, flat-only and
  rally-only windows).
  In flat windows it stays out (score ≈ 1.00, ≥1 trade via the fallback);
  in bear windows it loses 1–8% where buy-and-hold loses 8–25%.

## Implementation notes

`main.py` is standard library only and deterministic: no randomness, no
clock, no network. It mirrors the engine's fill rules exactly — it tracks
its own BTC balance, positions and pending orders, applying fills at the
next candle's open with the 0.3% fee — so the exposure it thinks it has is
the exposure it has. Prices are compared as integers where it matters
(quantities, balances); trend math uses log closes in float, which is
deterministic for identical inputs.
