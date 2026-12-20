#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TFX Collector（くりっく365 為替売買動向・週次）
------------------------------------------------
東京金融取引所が毎週火曜 10時頃（JST）に公表する、
前週火曜終了時点の通貨ペア別 売買別建玉数量（Excel）を取得する。

原本（約2年分・週次・全通貨ペア）を data/tfx/raw/ に保存し、
主要ペアを data/tfx/<PAIR>.csv（date,sell,buy,buy_pct）に変換・追記する。
※くりっく365は日本の個人中心の取引所FX。USL/JPY 等の「ラージ」は除外。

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
    convert()


PAIRS = {"USD/JPY": "USDJPY", "EUR/JPY": "EURJPY", "GBP/JPY": "GBPJPY", "AUD/JPY": "AUDJPY",
         "EUR/USD": "EURUSD", "GBP/USD": "GBPUSD", "AUD/USD": "AUDUSD", "EUR/AUD": "EURAUD",
         "GBP/AUD": "GBPAUD", "MXN/JPY": "MXNJPY", "TRY/JPY": "TRYJPY", "ZAR/JPY": "ZARJPY"}


def convert():
    import csv
    import xlrd
    src = RAW / "weekly_sellbuy.xls"
    if not src.exists():
        return
    sh = xlrd.open_workbook(str(src)).sheet_by_index(0)
    head = [str(sh.cell_value(0, c)).strip() for c in range(sh.ncols)]
    for c, name in enumerate(head):
        sym = PAIRS.get(name)
        if not sym:
            continue
        path = OUT / f"{sym}.csv"
        rows = {}
        if path.exists():
            for r in csv.DictReader(open(path, encoding="ascii")):
                rows[r["date"]] = r
        for i in range(3, sh.nrows):
            d = str(sh.cell_value(i, 0)).strip()
            try:
                m, dd, y = d.split("/")
                date = f"{y}-{m}-{dd}"
                sell, buy = int(float(sh.cell_value(i, c))), int(float(sh.cell_value(i, c + 1)))
            except Exception:  # noqa: BLE001
                continue
            tot = sell + buy
            rows[date] = {"date": date, "sell": sell, "buy": buy,
                          "buy_pct": f"{100 * buy / tot:.2f}" if tot else ""}
        with open(path, "w", newline="", encoding="ascii") as f:
            w = csv.DictWriter(f, ["date", "sell", "buy", "buy_pct"])
            w.writeheader()
            for k in sorted(rows):
                w.writerow(rows[k])
        print(f"{sym}: {len(rows)} weeks (latest {max(rows)})", flush=True)


if __name__ == "__main__":
    main()
