#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFTC Collector
--------------
CFTC の建玉明細（Legacy・Futures Only）から、非商業部門（投機筋）の
ロング・ショート・ネットを取得し、data/cftc/<SYMBOL>.csv に保存する。

・2026/12/16 から週2回：月曜時点→水曜、水曜時点→金曜に公表（米東部 15:30）。
  それ以前は火曜時点→金曜公表。
・ペアの向きに合わせて符号をそろえる（円先物は USDJPY と逆なので反転）。
・前回の報告日から 66 時間（月曜0時→水曜20時 / 水曜0時→金曜20時 UTC の手前）経つまでは取得しない。
  → 毎時の collect から呼んでも、実際に CFTC へアクセスするのは週に数回だけ。

CSV: report_date,publish_utc,noncomm_long,noncomm_short,net,net_change,open_interest
     （net はペアの向き。例：USDJPY の net がマイナス＝投機筋は円買い＝ドル円ショート）
"""
import argparse
import csv
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "data" / "cftc"
API = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"   # Legacy - Futures Only

# ペア: (CFTC 契約コード, 符号)  符号 -1 = 先物の向きとペアの向きが逆
MARKETS = {
    "EURUSD": ("099741", 1),    # EURO FX (CME)
    "GBPUSD": ("096742", 1),    # BRITISH POUND (CME)
    "AUDUSD": ("232741", 1),    # AUSTRALIAN DOLLAR (CME)
    "USDJPY": ("097741", -1),   # JAPANESE YEN (CME) → 反転
    "XAUUSD": ("088691", 1),    # GOLD (COMEX)
    "WTI": ("067651", 1),       # WTI CRUDE OIL (NYMEX)
}
YEARS_BACK = 3
WAIT_HOURS = 66
HEADER = ["report_date", "publish_utc", "noncomm_long", "noncomm_short", "net", "net_change", "open_interest"]


def log(msg):
    print(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def last_report_date(path):
    if not path.exists():
        return None
    rows = [r for r in csv.reader(open(path, encoding="ascii")) if r and r[0][:2] == "20"]
    return datetime.strptime(rows[-1][0], "%Y-%m-%d").replace(tzinfo=timezone.utc) if rows else None


def pick(row, *names):
    """Socrata の列名ゆれに備え、候補名を順に探す"""
    for n in names:
        if n in row:
            return row[n]
    for k in row:                       # 部分一致で探す
        if all(p in k for p in names[0].split("_")):
            return row[k]
    raise KeyError(f"列が見つからない: {names[0]}  利用可能: {sorted(row)[:40]}")


def fetch(code, since):
    params = {
        "cftc_contract_market_code": code,
        "$where": f"report_date_as_yyyy_mm_dd >= '{since:%Y-%m-%d}T00:00:00'",
        "$order": "report_date_as_yyyy_mm_dd ASC",
        "$limit": 5000,
    }
    last = None
    for i in range(3):
        try:
            r = requests.get(API, params=params, timeout=40)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"CFTC 取得失敗: {last}")


def publish_time(report_date):
    # 2026/12/14 以降：月曜→水曜、水曜→金曜（2日後）。それ以前：火曜→金曜（3日後）
    # 公表は米東部 15:30（冬時間 20:30 UTC、夏時間 19:30 UTC）
    days = 2 if report_date >= datetime(2026, 12, 14, tzinfo=timezone.utc) else 3
    return (report_date + timedelta(days=days)).replace(hour=20, minute=30)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="待ち時間に関係なく取得する")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=365 * YEARS_BACK)
    failed = 0

    for sym, (code, sign) in MARKETS.items():
        path = OUT_DIR / f"{sym}.csv"
        lr = last_report_date(path)
        if lr and not args.force and (now - lr).total_seconds() < WAIT_HOURS * 3600:
            log(f"{sym}: 最新 {lr:%Y-%m-%d}。次の公表前のためスキップ")
            continue
        try:
            rows = fetch(code, since)
        except Exception as e:  # noqa: BLE001
            log(f"{sym}: {e}")
            failed += 1
            continue
        if not rows:
            log(f"{sym}: データなし（契約コード {code}）")
            failed += 1
            continue

        out, prev = [], None
        for r in rows:
            d = datetime.strptime(pick(r, "report_date_as_yyyy_mm_dd")[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            lo = int(float(pick(r, "noncomm_positions_long_all")))
            sh = int(float(pick(r, "noncomm_positions_short_all")))
            oi = int(float(pick(r, "open_interest_all")))
            # 符号反転（円）の場合はロングとショートも入れ替えて、ペアの向きにそろえる
            L, S = (lo, sh) if sign > 0 else (sh, lo)
            net = L - S
            out.append([d.strftime("%Y-%m-%d"), publish_time(d).strftime("%Y-%m-%dT%H:%MZ"),
                        L, S, net, "" if prev is None else net - prev, oi])
            prev = net

        if lr and out[-1][0] == lr.strftime("%Y-%m-%d") and not args.force:
            log(f"{sym}: まだ新しい週のデータが公表されていない（最新 {out[-1][0]}）")
            continue
        with open(path, "w", newline="", encoding="ascii") as f:
            w = csv.writer(f, lineterminator="\r\n")
            w.writerow(HEADER)
            w.writerows(out)
        log(f"{sym}: {len(out)} 週分を保存（最新 {out[-1][0]}  ネット {out[-1][4]:+,}）")

    return 1 if failed == len(MARKETS) else 0


if __name__ == "__main__":
    sys.exit(main())
