#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TFX Collector（くりっく365 為替売買動向・週次）
------------------------------------------------
東京金融取引所が毎週火曜 10時頃（JST）に公表する、
前週火曜終了時点の通貨ペア別 売買別建玉数量（Excel）を取得する。

段階1（現在）: 公開URLを探して原本を data/tfx/raw/ に保存し、取得ログを残す。
段階2: 原本の形式を確認後、data/tfx/<PAIR>.csv（date,buy,sell,buy_pct）に変換する。

・6時間に1回だけアクセス（毎時の collect から呼んでも負荷をかけない）。
"""
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
OUT = BASE / "data" / "tfx"
RAW = OUT / "raw"
STATE = OUT / "state.json"
URLS = [
    "https://www.click365.jp/resorces/doc/weekly_sellbuy.xls",
    "https://www.tfx.co.jp/kawase/document/weekly_sellbuy.xls",
    "https://www.tfx.co.jp/kawase/document/fx_sellbuy.xls",
    "https://www.click365.jp/resorces/doc/weekly_sellbuy.xlsx",
]
MIN_INTERVAL_H = 6
UA = {"User-Agent": "Mozilla/5.0 (public-bias collector; weekly once)"}


def now():
    return datetime.now(timezone.utc)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    last = st.get("last_try")
    if last and (now() - datetime.fromisoformat(last)).total_seconds() < MIN_INTERVAL_H * 3600:
        print("skip (interval)")
        return
    st["last_try"] = now().isoformat(timespec="seconds")
    st["results"] = {}
    for url in URLS:
        try:
            r = requests.get(url, headers=UA, timeout=30, allow_redirects=True)
            ctype = r.headers.get("content-type", "")
            info = {"status": r.status_code, "type": ctype, "bytes": len(r.content), "final": r.url}
            if r.ok and len(r.content) > 1000 and "html" not in ctype.lower():
                name = url.rsplit("/", 1)[-1]
                h = hashlib.sha1(r.content).hexdigest()[:12]
                info["sha1"] = h
                if st.get("sha_" + name) != h:
                    (RAW / name).write_bytes(r.content)
                    stamp = now().strftime("%Y%m%d")
                    (RAW / f"{stamp}_{name}").write_bytes(r.content)
                    st["sha_" + name] = h
                    info["saved"] = True
        except Exception as e:  # noqa: BLE001
            info = {"error": repr(e)[:200]}
        st["results"][url] = info
        print(url, info, flush=True)
        time.sleep(2)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
