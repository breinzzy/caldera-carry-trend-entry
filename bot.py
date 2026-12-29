#!/usr/bin/env python3
"""Sierra Carry Desk: a calm funding-aware trend book for crypto perps.

The desk trades seven liquid Hyperliquid perpetuals on predicted.gg.
Every eight hours it re-scores each market from hourly spot candles
(trend, multi-day momentum, a one-day fade term) and nudges the score
against crowded funding. Position weights are volatility scaled and
capped, gross exposure stays near or below 1.4x equity, and a daily
ratchet plus per-position trailing stops keep single-day swings small,
which is what an MPPM(gamma=10) score rewards.
"""

import json
import math
import os
import statistics
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

VENUE = "https://api.predicted.gg"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) SierraCarryDesk/2.0"
RACE_END = datetime(2027, 1, 4, 21, 54, tzinfo=timezone.utc)
FLATTEN_AT = datetime(2027, 1, 4, 19, 0, tzinfo=timezone.utc)
HALVE_AT = datetime(2027, 1, 4, 12, 0, tzinfo=timezone.utc)

# symbol -> (kraken pair, weight cap as a fraction of equity)
MARKETS = {
    "BTC": ("XBTUSD", 0.34),
    "ETH": ("ETHUSD", 0.30),
    "SOL": ("SOLUSD", 0.26),
    "HYPE": ("HYPEUSD", 0.26),
    "NEAR": ("NEARUSD", 0.22),
    "XRP": ("XRPUSD", 0.26),
    "ZEC": ("ZECUSD", 0.30),
}
GROSS_CAP = 1.40
NET_CAP = 1.00
CHUNK_CAP = 0.12          # one opening order never exceeds 12% of equity
MIN_TRADE_USD = 800.0     # ignore rebalances smaller than this
DUST_USD = 25.0           # full closes below this are left alone
SLOT_HOURS = (0, 8, 16)   # UTC rebalance hours, 50 minute window
# venue quantity steps, as decimal places per market
QTY_DECIMALS = {"BTC": 5, "ETH": 4, "SOL": 2, "HYPE": 2,
                "NEAR": 1, "XRP": 0, "ZEC": 2}


def stamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def log(message):
    print(stamp(), message, flush=True)


def http_json(url, payload=None, headers=None, timeout=15):
    body = None
    hdrs = {"User-Agent": BROWSER_UA, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    if payload is not None:
        body = json.dumps(payload).encode()
        hdrs["Content-Type"] = "application/json"
    last_error = None
    for attempt in range(3):
        request = urllib.request.Request(url, data=body, headers=hdrs)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as reply:
                return json.loads(reply.read().decode())
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")[:300]
            raise RuntimeError(f"HTTP {error.code} for {url}: {detail}")
        except Exception as error:  # venue hiccups are routine; retry in slot
            last_error = error
            time.sleep(2 + attempt * 3)
    raise RuntimeError(f"request failed for {url}: {last_error}")


class Venue:
    """Thin predicted.gg client; every race order carries the mf1 tag."""

    def __init__(self, api_key, commit8, dry):
        self.api_key = api_key
        self.commit8 = commit8
        self.dry = dry
        self.counter = int(time.time()) % 90000 + 10000

    def call(self, path, payload=None):
        return http_json(
            VENUE + path,
            payload=payload,
            headers={"Authorization": "Bearer " + self.api_key},
        )

    def equity(self):
        account = self.call("/v1/account")
        return float(account["equity"]), account

    def positions(self):
        """Return {base_symbol: (qty, market_value_usd, entry_px, mark_px)}."""
        raw = self.call("/v1/positions")
        rows = raw.get("items") or raw.get("positions") or []
        book = {}
        for row in rows:
            symbol = str(row.get("symbol", ""))
            base = symbol.split("-")[0].split("_")[0]
            if base not in MARKETS:
                continue
            qty = float(row.get("qty") or row.get("quantity") or 0)
            value = float(
                row.get("market_value") or row.get("value")
                or row.get("notional") or 0
            )
            entry = float(row.get("avg_cost") or row.get("avg_entry_price")
                          or row.get("entry_price") or 0)
            mark = float(row.get("mark_price") or row.get("price") or 0)
            if qty:
                book[base] = (qty, value, entry, mark)
        return book

    def order(self, base, side, qty):
        self.counter += 1
        tag = f"mf1.{self.commit8}.{self.counter}"
        places = QTY_DECIMALS[base]
        qty_text = f"{round(qty, places):.{places}f}"
        payload = {
            "client_order_id": tag,
            "symbol": f"{base}-PERP.HYPERLIQUID",
            "asset_class": "crypto",
            "side": side,
            "qty": qty_text,
            "type": "market",
            "time_in_force": "gtc",
        }
        if self.dry:
            log(f"DRY {tag} {side} {base} {qty_text}")
            return {"dry": True}
        answer = self.call("/v1/orders", payload)
        order = answer.get("order", answer)
        log(f"ORDER {tag} {side} {base} {qty_text} id={order.get('id')}")
        return answer


def hourly_closes(pair):
    url = f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=60"
    data = http_json(url, timeout=20)
    series = next(iter(data["result"].values()))
    return [float(candle[4]) for candle in series]


def ema(values, span):
    weight = 2.0 / (span + 1.0)
    level = values[0]
    for value in values[1:]:
        level = value * weight + level * (1.0 - weight)
    return level


def funding_rates():
    """Hourly funding per base symbol from Hyperliquid; {} on failure."""
    try:
        data = http_json(
            "https://api.hyperliquid.xyz/info",
            payload={"type": "metaAndAssetCtxs"},
            timeout=8,
        )
        universe = data[0]["universe"]
        contexts = data[1]
        rates = {}
        for asset, ctx in zip(universe, contexts):
            if asset["name"] in MARKETS and ctx.get("funding") is not None:
                rates[asset["name"]] = float(ctx["funding"])
        return rates
    except Exception as error:
        log(f"funding unavailable, tilt off: {error}")
        return {}


def score_market(closes, funding):
    """Blend trend, momentum and fade into roughly a -2..+2 score."""
    price = closes[-1]
    trend = math.log(ema(closes[-120:], 24) / ema(closes[-120:], 96)) * 22.0
    mom_3d = math.log(price / closes[-73]) * 8.0
    mom_7d = math.log(price / closes[-169]) * 4.2
    fade_1d = math.log(price / closes[-25]) * 3.4
    score = trend + mom_3d + mom_7d - fade_1d
    if funding is not None:
        # Baseline funding near +0.00125%/hr mildly penalises longs;
        # crowded funding above +0.003%/hr penalises them harder.
        score -= max(0.0, funding - 0.000004) * 9000.0
        if funding < 0:
            score += min(0.25, -funding * 6000.0)
    hourly = [math.log(b / a) for a, b in zip(closes[-97:], closes[-96:])]
    vol = statistics.pstdev(hourly) if len(hourly) > 10 else 0.01
    return max(-2.2, min(2.2, score)), max(vol, 0.0015), price


def desired_weights(scores, vols, funding):
    weights = {}
    for base, score in scores.items():
        cap = MARKETS[base][1]
        raw = score * 0.24 * (0.006 / vols[base])
        weight = max(-cap, min(cap, raw))
        if abs(weight) < 0.035:
            weight = 0.0
        weights[base] = weight
    # Structural carry: lean short the majors when funding is rich and
    # the trend is not strongly against us.
    for base in ("BTC", "ETH", "SOL", "HYPE"):
        rate = funding.get(base)
        if rate is not None and rate > 0.00003 and scores[base] < 0.8:
            weights[base] = min(weights[base], -0.13)
    gross = sum(abs(w) for w in weights.values())
    if gross > GROSS_CAP:
        weights = {b: w * GROSS_CAP / gross for b, w in weights.items()}
    net = sum(weights.values())
    if abs(net) > NET_CAP:
        trim = (abs(net) - NET_CAP) / max(gross, 1e-9)
        weights = {
            b: w - math.copysign(min(abs(w), trim * abs(w)), net)
            for b, w in weights.items()
        }
    return weights


class Desk:
    def __init__(self):
        self.venue = Venue(
            os.environ["CT_API_KEY"],
            os.environ.get("RACE_COMMIT8", "00000000"),
            os.environ.get("DRY", "") == "1",
        )
        self.state_path = os.environ.get("BOT_STATE", "bot-state.json")
        self.state = self.load_state()

    def load_state(self):
        try:
            with open(self.state_path) as handle:
                return json.load(handle)
        except Exception:
            return {"slots": [], "peaks": {}, "entries": {},
                    "cooldown": {}, "day_start": {}, "guard": {},
                    "locked": []}

    def save_state(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as handle:
            json.dump(self.state, handle)
        os.replace(tmp, self.state_path)

    def trade_toward(self, base, target_usd, book, equity, price):
        """Move one position toward its dollar target, chunked if opening."""
        qty_now, value_now = (book.get(base, (0.0, 0.0, 0, 0)))[:2]
        delta = target_usd - value_now
        closing = (value_now > 0 and target_usd < value_now) or \
                  (value_now < 0 and target_usd > value_now)
        full_close = abs(target_usd) < 1.0 and abs(value_now) > DUST_USD
        if abs(delta) < MIN_TRADE_USD and not full_close:
            return 0
        if price <= 0:
            return 0
        side = "buy" if delta > 0 else "sell"
        remaining = abs(delta)
        sent = 0
        while remaining > DUST_USD:
            if closing:
                chunk = remaining
            else:
                chunk = min(remaining, CHUNK_CAP * equity)
            qty = chunk / price
            if qty * price < 5:
                break
            self.venue.order(base, side, qty)
            sent += 1
            remaining -= chunk
            if closing:
                break
            time.sleep(1)
        return sent

    def flatten(self, book, equity, prices):
        for base, (qty, value, _entry, mark) in list(book.items()):
            price = mark or prices.get(base, 0)
            if price > 0 and abs(value) > DUST_USD:
                self.trade_toward(base, 0.0, book, equity, price)

    def rebalance(self, scale=1.0):
        equity, _account = self.venue.equity()
        funding = funding_rates()
        scores, vols, prices = {}, {}, {}
        for base, (pair, _cap) in MARKETS.items():
            closes = hourly_closes(pair)
            scores[base], vols[base], prices[base] = score_market(
                closes, funding.get(base))
        weights = desired_weights(scores, vols, funding)
        now = time.time()
        for base in list(weights):
            if self.state["cooldown"].get(base, 0) > now:
                weights[base] = 0.0
        book = self.venue.positions()
        log(
            "rebalance equity=%.2f scale=%.2f scores=%s targets=%s" % (
                equity, scale,
                ",".join(f"{b}:{scores[b]:+.2f}" for b in MARKETS),
                ",".join(f"{b}:{weights[b] * scale:+.1%}"
                         for b in MARKETS if weights[b]),
            )
        )
        # Reductions first so margin is freed before new risk goes on.
        ordered = sorted(
            MARKETS,
            key=lambda b: abs(weights[b] * scale * equity
                              - book.get(b, (0, 0, 0, 0))[1]),
            reverse=True,
        )
        for base in ordered:
            target = weights[base] * scale * equity
            current = book.get(base, (0, 0, 0, 0))[1]
            if abs(target) < abs(current) or (target * current < 0):
                self.trade_toward(base, target, book, equity, prices[base])
        book = self.venue.positions()
        for base in ordered:
            target = weights[base] * scale * equity
            current = book.get(base, (0, 0, 0, 0))[1]
            if abs(target) >= abs(current) and target * current >= 0:
                self.trade_toward(base, target, book, equity, prices[base])
        book = self.venue.positions()
        log("book " + ",".join(
            f"{b}:{book[b][1]:+.0f}" for b in sorted(book)) or "book flat")
        self.save_state()

    def guard_day(self):
        """Daily ratchet: halve on a strong move, lock on an extreme one."""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        equity, _account = self.venue.equity()
        start = self.state["day_start"].setdefault(today, equity)
        change = equity / start - 1.0
        if today in self.state["locked"]:
            return 0.0
        if change <= -0.020 or change >= 0.030:
            log(f"GUARD lock day {today} change={change:+.2%}")
            self.state["locked"].append(today)
            self.flatten(self.venue.positions(), equity, {})
            self.save_state()
            return 0.0
        if change <= -0.012 or change >= 0.018:
            if self.state["guard"].get(today) != "half":
                log(f"GUARD halve day {today} change={change:+.2%}")
                self.state["guard"][today] = "half"
                self.save_state()
                self.rebalance(scale=0.5)
            return 0.5
        return 1.0

    def watch_stops(self):
        book = self.venue.positions()
        equity, _account = self.venue.equity()
        for base, (qty, value, entry, mark) in list(book.items()):
            if not entry or not mark or abs(value) <= DUST_USD:
                continue
            direction = 1 if qty > 0 else -1
            move = direction * (mark / entry - 1.0)
            peak = max(self.state["peaks"].get(base, move), move)
            self.state["peaks"][base] = peak
            giveback = peak - move
            if giveback >= 0.012 or move <= -0.014:
                log(f"STOP {base} move={move:+.2%} giveback={giveback:.2%}")
                self.trade_toward(base, 0.0, book, equity, mark)
                self.state["cooldown"][base] = time.time() + 12 * 3600
                self.state["peaks"].pop(base, None)
        for base in list(self.state["peaks"]):
            if base not in book:
                self.state["peaks"].pop(base, None)
        self.save_state()

    def run(self):
        log(f"Sierra Carry Desk start commit8={self.venue.commit8} "
            f"dry={self.venue.dry}")
        first = not self.state["slots"]
        while datetime.now(timezone.utc) < RACE_END:
            try:
                now = datetime.now(timezone.utc)
                scale = self.guard_day()
                if now >= FLATTEN_AT:
                    if "final-flat" not in self.state["slots"]:
                        log("final flatten")
                        equity, _a = self.venue.equity()
                        self.flatten(self.venue.positions(), equity, {})
                        self.state["slots"].append("final-flat")
                        self.save_state()
                elif scale > 0:
                    slot = now.strftime("%Y-%m-%d-") + str(now.hour // 8)
                    in_window = now.hour in SLOT_HOURS and now.minute < 50
                    if first or (in_window and slot not in self.state["slots"]):
                        if now >= HALVE_AT:
                            scale = min(scale, 0.5)
                        self.rebalance(scale=scale)
                        self.state["slots"].append(slot)
                        self.save_state()
                        first = False
                    self.watch_stops()
            except Exception as error:
                log(f"loop error: {error}")
            time.sleep(60)
        log("race window over, desk stops")


if __name__ == "__main__":
    Desk().run()
