# BTC Ledger trend bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/aixjj/make-fun-btc-ledger-20261207/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/aixjj/make-fun-btc-ledger-20261207/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A slow, selective trend follower for make.fun's **BTC Ledger: Trade 14
Assets, Keep the Most BTC** (`u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`).
It trades ETH, SOL and RAY against BTC on 15-minute candles, starting from
1 BTC of paper money. Score = final BTC × (1 − worst drawdown).

## How it decides

- **Enter** when an asset's 12-step return tops +1.0% *and* its 24-step return
  tops +0.8% *and* at least two of the three assets are showing the same
  strength (real rallies move the whole complex; lone spikes are noise).
  Size: 50% of total holdings per entry.
- **Exit** when the 12-step return falls below −2.0% or the 24-step return
  below −1.0%; 5% stop-loss below the entry close.
- **Drawdown brake**: if its own equity falls 4% off its peak, it sells
  everything and sits out 24 steps.
- No new buys after step 276; a late-window fallback guarantees the
  ≥1-trade bar for prizes in a quiet window.

Full reasoning, numbers and robustness checks: see `STRATEGY.md`.

## Run it

```sh
# pipe practice candles in protocol format through the bot
python3 main.py < candles.ndjson > decisions.ndjson
```

## Grade it locally

```sh
KIT=~/workspace/make-fun-btc-ledger/kit/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-kit
node $KIT/cli/makefun.mjs grade-local --kit $KIT --bot . --driver process
```

Practice-window result (Dec 1–4, 288 steps): **score 1.0454 BTC**
(final 1.0679 BTC, worst drawdown 2.10%, 2 trades) — vs hold 1.0000
(0 trades) and the momentum baseline 0.6209.
