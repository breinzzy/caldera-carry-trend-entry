#!/usr/bin/env python3
"""Bind the Sierra Carry Desk agent to this make.fun entry.

Computes the deterministic mf1 nonce from the competition slug, the
make.fun account id and the predicted.gg agent id, rests a far below
touch limit buy carrying that nonce as its client_order_id, and writes
PREDICTED.json with the handle plus the signed order receipt.
"""

import base64
import hashlib
import json
import os
import sys
import urllib.request

SLUG = "predicted-crypto-week-02"
ACCOUNT_ID = "01a1f946-d8f5-778f-a227-9ae26b184696"
HANDLE = "sierra-carry-desk"
AGENT_ID = "agt_bwtxrq3qptgu6c3wf5ssirab2u"


def nonce():
    seed = f"makefun predicted bind v1\n{SLUG}\n{ACCOUNT_ID}\n{AGENT_ID}"
    digest = hashlib.sha256(seed.encode()).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def main():
    api_key = os.environ["CT_API_KEY"]
    payload = {
        "client_order_id": nonce(),
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "qty": "0.0001",
        "type": "limit",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    request = urllib.request.Request(
        "https://api.predicted.gg/v1/orders",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 SierraCarryDesk/2.0",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as reply:
        answer = json.loads(reply.read().decode())
    document = {
        "handle": HANDLE,
        "order": answer.get("order", answer),
        "receipt": answer.get("receipt", {}),
    }
    out = sys.argv[1] if len(sys.argv) > 1 else "PREDICTED.json"
    with open(out, "w") as handle:
        json.dump(document, handle, indent=2)
    print("wrote", out, "nonce", payload["client_order_id"])


if __name__ == "__main__":
    main()
