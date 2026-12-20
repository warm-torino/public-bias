#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GLD Collector（金ETF SPDR Gold Shares の保有量・日次）
------------------------------------------------------
ゴールドはリテール比率と値動きの相関が弱いため、中長期資金の流れ（ETF保有量）を比較用に集める。

段階1（現在）: 公開されている過去データCSVの所在を確認し（2026/12/20時点、既知URLはPDFを返すため未取得）、取れた原本を data/gld/raw/ に保存する。
段階2: 形式確認後、data/gld/GLD.csv（date,tonnes,nav_usd 等）に変換する。

・12時間に1回だけアクセス。失敗しても他の収集は止めない。
"""
import hashlib, json, time
from datetime import datetime, timezone
from pathlib import Path
import requests

BASE = Path(__file__).resolve().parent
OUT = BASE / "data" / "gld"; RAW = OUT / "raw"; STATE = OUT / "state.json"
URLS = [
    "https://www.spdrgoldshares.com/assets/dynamic/GLD/GLD_US_archive_EN.csv",
    "https://www.spdrgoldshares.com/assets/dynamic/GLD/GLD_US_archive_EN.xlsx",
]
MIN_INTERVAL_H = 12
UA = {"User-Agent": "Mozilla/5.0 (public-bias collector; daily once)"}

def now(): return datetime.now(timezone.utc)

def main():
    RAW.mkdir(parents=True, exist_ok=True)
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    last = st.get("last_try")
    if last and (now() - datetime.fromisoformat(last)).total_seconds() < MIN_INTERVAL_H * 3600:
        print("skip (interval)"); return
    st["last_try"] = now().isoformat(timespec="seconds"); st["results"] = {}
    for url in URLS:
        try:
            r = requests.get(url, headers=UA, timeout=30)
            ct = r.headers.get("content-type", "")
            info = {"status": r.status_code, "type": ct, "bytes": len(r.content)}
            if r.ok and len(r.content) > 1000 and "html" not in ct.lower() and not r.content.startswith(b"%PDF"):
                name = url.rsplit("/", 1)[-1]; h = hashlib.sha1(r.content).hexdigest()[:12]
                if st.get("sha_" + name) != h:
                    (RAW / name).write_bytes(r.content); st["sha_" + name] = h; info["saved"] = True
        except Exception as e:  # noqa: BLE001
            info = {"error": repr(e)[:200]}
        st["results"][url] = info; print(url, info, flush=True); time.sleep(2)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
