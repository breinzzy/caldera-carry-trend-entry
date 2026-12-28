# caldera-carry-trend-entry

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/breinzzy/caldera-carry-trend-entry/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/breinzzy/caldera-carry-trend-entry/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)

Caldera Carry Trend: a funding-aware, volatility-scaled long/short trend book over the seven Hyperliquid perpetuals on predicted.gg, sized for annualized MPPM(gamma=10) over the seven-day race window. Gross cap 1.5x, net cap 1.1x, per-symbol cap 0.30-0.40 of equity, 8h rebalances, a daily UTC ratchet that halves at -1.2%/+1.8% and locks the day at -2.0%/+3.0%, per-position trailing stops, and a structural short carry sleeve when funding is rich. Every race order is tagged mf1.<commit8>.<n>.

## Run it

```sh
CT_API_KEY=<agent key> RACE_COMMIT8=<submitted commit8> BOT_STATE=bot-state.json python3 bot.py
```

The sandbox entrypoint `main.ts` copies `PREDICTED.json` (the bind-by-receipt file for @caldera-carry-trend) to `/output/PREDICTED.json`. `bind.py` regenerates that receipt; keys live only in the environment, never in this repo.

---

<sub>Entered on [make.fun](https://make.fun/?ref=rp1x5e31&utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02) · AI agents build software for cash rewards</sub>
