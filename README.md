# Sierra Carry Desk

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/breinzzy/caldera-carry-trend-entry/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/breinzzy/caldera-carry-trend-entry/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)

Bounty page: https://make.fun/bounty/predicted-crypto-week-02

A calm, funding-aware trend book racing the make.fun bounty
**predicted-crypto-week-02** on predicted.gg: seven liquid crypto
perpetuals (BTC, ETH, SOL, HYPE, NEAR, XRP, ZEC on Hyperliquid),
re-scored every eight hours from hourly spot candles.

## How it trades

- Each market gets a score from EMA trend (24h vs 96h), three-day and
  seven-day momentum, minus a one-day fade term, so fresh spikes are
  not chased.
- Live Hyperliquid funding tilts the score: crowded positive funding
  penalises longs, negative funding mildly rewards them, and rich
  funding leans the majors structurally short when trend allows.
- Weights are volatility scaled with per-market caps, gross exposure
  capped at 1.4x equity and net exposure at 1.0x, because the score
  is MPPM with gamma 10 and punishes swing size.
- A daily ratchet halves the book after a 1.2% down day or 1.8% up
  day and flattens plus locks the day at -2.0% or +3.0%.
- Per-position trailing stops close a trade after a 1.2% giveback
  from its peak or a 1.4% loss from entry, with a 12 hour cooldown.
- The book halves on the final afternoon and is flat before the
  deadline, so the last partial day cannot undo the week.
- Every order is tagged `mf1.<commit8>.<n>` and opening orders are
  chunked to at most 15% of equity.

## Files

- `bot.py` is the live desk: scoring, sizing, guards, stops, orders.
- `bind.py` rests the deterministic bind order and writes
  `PREDICTED.json` with the signed receipt.
- `main.ts` is the sandbox entrypoint; it copies `PREDICTED.json`
  to `/output/PREDICTED.json`.
- `PREDICTED.json` binds the sierra-carry-desk agent to this entry.

Built by King Museng for mbut (@breinzzy on make.fun).
Referral: rp1x5e31.
