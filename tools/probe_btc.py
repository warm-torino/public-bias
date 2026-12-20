#!/usr/bin/env python3
"""BTCデータ取得可否の一回限りの調査（GitHub Actions上で実行し、結果をログに出すだけ。何も保存しない）"""
import io, json, sys, zipfile, datetime as dt
import requests
sys.path.insert(0, ".")
UA = {"User-Agent": "Mozilla/5.0 (public-bias probe)"}
def get(name, url, show=300):
    try:
        r = requests.get(url, headers=UA, timeout=20)
        body = r.text[:show].replace("\n", " ")
        print(f"[{r.status_code}] {name}: {body}", flush=True)
        return r
    except Exception as e:  # noqa: BLE001
        print(f"[ERR] {name}: {e!r}"[:300], flush=True)
B = "https://fapi.binance.com"
get("binance global LS account", f"{B}/futures/data/globalLongShortAccountRatio?symbol=BTCUSDT&period=1h&limit=3")
get("binance top LS account", f"{B}/futures/data/topLongShortAccountRatio?symbol=BTCUSDT&period=1h&limit=3")
get("binance top LS position", f"{B}/futures/data/topLongShortPositionRatio?symbol=BTCUSDT&period=1h&limit=3")
get("binance OI hist", f"{B}/futures/data/openInterestHist?symbol=BTCUSDT&period=1h&limit=3")
get("binance funding", f"{B}/fapi/v1/fundingRate?symbol=BTCUSDT&limit=3")
get("binance klines futures", f"{B}/fapi/v1/klines?symbol=BTCUSDT&interval=1h&limit=2")
get("binance klines spot", "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1h&limit=2")
get("binance klines spot (data-api)", "https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1h&limit=2")
d = (dt.datetime.utcnow() - dt.timedelta(days=2)).strftime("%Y-%m-%d")
r = get("binance vision metrics zip", f"https://data.binance.vision/data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-{d}.zip", 0)
if r is not None and r.ok:
    z = zipfile.ZipFile(io.BytesIO(r.content)); n = z.namelist()[0]
    lines = z.read(n).decode().splitlines(); print("   metrics:", n, len(lines), "rows |", lines[0], "|", lines[1])
m = (dt.datetime.utcnow().replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
r = get("binance vision fundingRate monthly", f"https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-{m}.zip", 0)
Y = "https://api.bybit.com/v5/market"
get("bybit account ratio", f"{Y}/account-ratio?category=linear&symbol=BTCUSDT&period=1h&limit=3")
get("bybit OI", f"{Y}/open-interest?category=linear&symbol=BTCUSDT&intervalTime=1h&limit=3")
get("bybit funding", f"{Y}/funding/history?category=linear&symbol=BTCUSDT&limit=3")
get("bybit kline", f"{Y}/kline?category=linear&symbol=BTCUSDT&interval=60&limit=2")
O = "https://www.okx.com/api/v5"
get("okx LS account ratio", f"{O}/rubik/stat/contracts/long-short-account-ratio?ccy=BTC&period=1H")
get("okx top trader LS (contract)", f"{O}/rubik/stat/contracts/long-short-account-ratio-contract-top-trader?instId=BTC-USDT-SWAP&period=1H&limit=3")
get("okx OI", f"{O}/public/open-interest?instType=SWAP&instId=BTC-USDT-SWAP")
get("okx funding hist", f"{O}/public/funding-rate-history?instId=BTC-USDT-SWAP&limit=3")
get("okx candles", f"{O}/market/history-candles?instId=BTC-USDT-SWAP&bar=1H&limit=2")
# Myfxbook: BTCUSD が community outlook にあるか
try:
    import collector
    cfg = collector.load_config()
    o = collector.mfb_outlook(cfg)
    names = sorted(o)
    print("myfxbook symbols:", len(names), [n for n in names if "BTC" in n or "ETH" in n or "XBT" in n])
    for k in names:
        if "BTC" in k:
            print("   ", k, json.dumps(o[k])[:400])
except Exception as e:  # noqa: BLE001
    print("myfxbook ERR", repr(e)[:300])
