import math
import datetime
import pytz
import requests
import yfinance as yf


class InstitutionalSMCAlphaEngine:
    """
    Mesin Kuantitatif & Hybrid Alpha Full-Stack Top-Down (1MON -> W1 -> D1 -> H4 -> H1 -> M30 -> M15 -> M5 -> M1).
    Menggabungkan:
      1. Institutional Order Flow + Liquidity Sweep + SMC/ICT (OB, Breaker Block, FVG, 50% CE, Fib OTE, Killzones, SMT)
      2. Multi-Timeframe Confluence Pullback (MCP) + Validasi Candle Penutup (Engulfing / Pin Bar / Breakout-Retest)
      3. AI-Enhanced Breakout + Volume Z-Score + CVD + Absorption di Area Sweep
      4. Strict Anti-Forced Signal Gate: Wajib WAIT_STRUCTURE jika H1 vs H4 berlawanan arah atau anchor TF belum sepakat.
    """

    TF_ORDER = ["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "1MON"]

    def __init__(self):
        self.min_rr = 2.5
        self.min_confluence_score = 75
        self.wib = pytz.timezone("Asia/Jakarta")
        self.asset_telemetry = {}
        self._cycle_ohlc_cache: dict[tuple[str, str], list[dict]] = {}

    def _fetch_ohlc_series(self, symbol: str, interval_key: str) -> list[dict]:
        cache_key = (symbol.upper(), interval_key)
        if cache_key in self._cycle_ohlc_cache:
            return self._cycle_ohlc_cache[cache_key]

        sym = symbol.upper()
        bars_result: list[dict] = []

        if "BTC" in sym or "ETH" in sym:
            pair = "ETHUSDT" if "ETH" in sym else "BTCUSDT"
            okx_inst = "ETH-USDT" if "ETH" in sym else "BTC-USDT"
            binance_map = {
                "M1": ("1m", 100),
                "M5": ("5m", 100),
                "M15": ("15m", 100),
                "M30": ("30m", 100),
                "H1": ("1h", 120),
                "H4": ("4h", 120),
                "D1": ("1d", 120),
                "W1": ("1w", 80),
                "1MON": ("1M", 48),
            }
            tf_str, lim = binance_map.get(interval_key, ("1h", 100))
            try:
                url = f"https://api.binance.com/api/v3/klines?symbol={pair}&interval={tf_str}&limit={lim}"
                r = requests.get(url, timeout=6)
                if r.status_code == 200:
                    bars_result = [
                        {
                            "open": float(k[1]),
                            "high": float(k[2]),
                            "low": float(k[3]),
                            "close": float(k[4]),
                            "volume": float(k[5]),
                        }
                        for k in r.json()
                    ]
            except Exception:
                pass

            if not bars_result:
                okx_bar_map = {
                    "M1": "1m",
                    "M5": "5m",
                    "M15": "15m",
                    "M30": "30m",
                    "H1": "1H",
                    "H4": "4H",
                    "D1": "1Dutc",
                    "W1": "1Wutc",
                    "1MON": "1Mutc",
                }
                okx_bar = okx_bar_map.get(interval_key, "1H")
                try:
                    okx_url = f"https://www.okx.com/api/v5/market/candles?instId={okx_inst}&bar={okx_bar}&limit={lim}"
                    r_okx = requests.get(okx_url, timeout=6)
                    if r_okx.status_code == 200:
                        raw_candles = r_okx.json().get("data", [])
                        if raw_candles:
                            bars_result = [
                                {
                                    "open": float(k[1]),
                                    "high": float(k[2]),
                                    "low": float(k[3]),
                                    "close": float(k[4]),
                                    "volume": float(k[5]),
                                }
                                for k in reversed(raw_candles)
                            ]
                except Exception:
                    pass

            self._cycle_ohlc_cache[cache_key] = bars_result
            return bars_result

        yf_map = {
            "M1": ("5d", "1m"),
            "M5": ("5d", "5m"),
            "M15": ("5d", "15m"),
            "M30": ("1mo", "30m"),
            "H1": ("2mo", "60m"),
            "H4": ("6mo", "60m"),
            "D1": ("2y", "1d"),
            "W1": ("5y", "1wk"),
            "1MON": ("10y", "1mo"),
        }
        period, yf_int = yf_map.get(interval_key, ("1mo", "60m"))
        tickers = ("SI=F", "XAGUSD=X") if "XAG" in sym else ("GC=F", "XAUUSD=X")
        for ticker in tickers:
            try:
                df = yf.Ticker(ticker).history(period=period, interval=yf_int)
                if df is not None and not df.empty:
                    if interval_key == "H4":
                        df = df.resample("4h").agg(
                            {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
                        ).dropna()
                    bars = [
                        {
                            "open": float(row["Open"]),
                            "high": float(row["High"]),
                            "low": float(row["Low"]),
                            "close": float(row["Close"]),
                            "volume": float(row.get("Volume", 0.0)),
                        }
                        for _, row in df.tail(120).iterrows()
                    ]
                    if len(bars) >= 15:
                        bars_result = bars
                        break
            except Exception:
                continue

        self._cycle_ohlc_cache[cache_key] = bars_result
        return bars_result

    def _detect_smt_divergence(self, symbol: str, primary_bars: list[dict]) -> dict:
        sym_u = symbol.upper()
        if "XAU" in sym_u or "GOLD" in sym_u:
            try:
                from sniper_antimanip_gate import detect_smt_divergence_xau_xag
                gate_smt = detect_smt_divergence_xau_xag() or {}
                raw_sig = str(gate_smt.get("smt_signal") or "NONE").upper()
                if "BULL" in raw_sig:
                    sig = "BULLISH"
                elif "BEAR" in raw_sig:
                    sig = "BEARISH"
                else:
                    sig = "NEUTRAL"
                return {
                    "smt_signal": sig,
                    "smt_label": f"Gate3B SMT M15 ({raw_sig})",
                    "source": "GATE_3B_SSOT",
                    "bonus_scored_in_gate3b": True,
                }
            except Exception:
                return {
                    "smt_signal": "NEUTRAL",
                    "smt_label": "Gate3B SMT Unavailable",
                    "source": "GATE_3B_SSOT",
                    "bonus_scored_in_gate3b": True,
                }

        if len(primary_bars) < 16:
            return {"smt_signal": "NEUTRAL", "smt_label": "SMT Netral", "bonus_scored_in_gate3b": False}

        corr_symbol = "ETHUSDT" if "BTC" in sym_u else "XAGUSD"
        corr_bars = self._fetch_ohlc_series(corr_symbol, "M15")
        if len(corr_bars) < 16:
            return {"smt_signal": "NEUTRAL", "smt_label": "SMT Netral", "bonus_scored_in_gate3b": False}

        p_prev_low = min(b["low"] for b in primary_bars[-14:-4])
        p_curr_low = min(b["low"] for b in primary_bars[-4:])
        c_prev_low = min(b["low"] for b in corr_bars[-14:-4])
        c_curr_low = min(b["low"] for b in corr_bars[-4:])

        p_prev_high = max(b["high"] for b in primary_bars[-14:-4])
        p_curr_high = max(b["high"] for b in primary_bars[-4:])
        c_prev_high = max(b["high"] for b in corr_bars[-14:-4])
        c_curr_high = max(b["high"] for b in corr_bars[-4:])

        if p_curr_low < p_prev_low and c_curr_low > c_prev_low:
            return {
                "smt_signal": "BULLISH",
                "smt_label": f"Bullish SMT ({symbol} LL vs {corr_symbol} HL)",
                "bonus_scored_in_gate3b": False,
            }
        if p_curr_high > p_prev_high and c_curr_high < c_prev_high:
            return {
                "smt_signal": "BEARISH",
                "smt_label": f"Bearish SMT ({symbol} HH vs {corr_symbol} LH)",
                "bonus_scored_in_gate3b": False,
            }
        return {"smt_signal": "NEUTRAL", "smt_label": "SMT Terkorelasi Normal", "bonus_scored_in_gate3b": False}

    def _fetch_derivatives_matrix(self, symbol: str, recent_bars: list[dict]) -> dict:
        if "BTC" not in symbol.upper():
            return {"oi_delta_pct": 0.0, "funding_pct": 0.0, "regime_bias": "NEUTRAL", "regime_label": "Spot/CFD Macro"}

        oi_delta_pct = 0.0
        funding_pct = 0.0
        oi_fetched = False
        fr_fetched = False

        try:
            r_oi = requests.get(
                "https://fapi.binance.com/futures/data/openInterestHist?symbol=BTCUSDT&period=15m&limit=5",
                timeout=5,
            )
            if r_oi.status_code == 200 and len(r_oi.json()) >= 2:
                arr = r_oi.json()
                oi_old = float(arr[0]["sumOpenInterest"])
                oi_new = float(arr[-1]["sumOpenInterest"])
                if oi_old > 0:
                    oi_delta_pct = round(((oi_new - oi_old) / oi_old) * 100.0, 2)
                    oi_fetched = True
        except Exception:
            pass

        if not oi_fetched:
            try:
                r_okx_oi = requests.get(
                    "https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-volume?ccy=BTC&period=15m",
                    timeout=5,
                )
                if r_okx_oi.status_code == 200:
                    arr = r_okx_oi.json().get("data", [])
                    if len(arr) >= 5:
                        oi_new = float(arr[0][1])
                        oi_old = float(arr[4][1])
                        if oi_old > 0:
                            oi_delta_pct = round(((oi_new - oi_old) / oi_old) * 100.0, 2)
            except Exception:
                pass

        try:
            r_fr = requests.get("https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT", timeout=5)
            if r_fr.status_code == 200:
                funding_pct = round(float(r_fr.json().get("lastFundingRate", 0.0)) * 100.0, 4)
                fr_fetched = True
        except Exception:
            pass

        if not fr_fetched:
            try:
                r_okx_fr = requests.get(
                    "https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP",
                    timeout=5,
                )
                if r_okx_fr.status_code == 200:
                    fr_data = (r_okx_fr.json().get("data") or [{}])[0]
                    if fr_data.get("fundingRate") is not None:
                        funding_pct = round(float(fr_data["fundingRate"]) * 100.0, 4)
            except Exception:
                pass

        price_up = recent_bars[-1]["close"] >= recent_bars[-5]["close"] if len(recent_bars) >= 5 else True
        if funding_pct >= 0.03:
            regime_bias = "BEARISH"
            regime_label = f"Overheated Long Funding ({funding_pct}%) - Waspada Long Squeeze"
        elif not price_up and oi_delta_pct > 0.35 and funding_pct <= 0.005:
            regime_bias = "BULLISH"
            regime_label = f"Short Squeeze Buildup (OI +{oi_delta_pct}%, FR {funding_pct}%)"
        elif price_up and oi_delta_pct > 0.35:
            regime_bias = "BULLISH"
            regime_label = f"Fresh Institutional Longs (OI +{oi_delta_pct}%)"
        elif not price_up and oi_delta_pct > 0.35:
            regime_bias = "BEARISH"
            regime_label = f"Aggressive Short Buildup (OI +{oi_delta_pct}%)"
        else:
            regime_bias = "NEUTRAL"
            regime_label = f"OI Delta {oi_delta_pct}% | FR {funding_pct}%"

        return {
            "oi_delta_pct": oi_delta_pct,
            "funding_pct": funding_pct,
            "regime_bias": regime_bias,
            "regime_label": regime_label,
        }

    def _evaluate_killzone_and_asian_sweep(self, m15_bars: list[dict], live_price: float) -> dict:
        now_wib = datetime.datetime.now(self.wib)
        hr = now_wib.hour
        try:
            from sniper_antimanip_gate import check_killzone_wib
            kz_gate = check_killzone_wib(now_wib)
            is_prime = bool(kz_gate.get("allowed", False))
            sess = str(kz_gate.get("session") or "OFF_KILLZONE")
        except Exception:
            hhmm = hr * 60 + now_wib.minute
            in_lon = (14 * 60) <= hhmm <= (17 * 60)
            in_ny = (19 * 60 + 30) <= hhmm <= (23 * 60)
            is_prime = bool(in_lon or in_ny)
            sess = "LONDON_KILLZONE" if in_lon else ("NY_OVERLAP_KILLZONE" if in_ny else "OFF_KILLZONE")

        if is_prime:
            kz_name = sess
        elif 2 <= hr < 7:
            kz_name = "DEAD_ZONE_ROLLOVER"
        else:
            kz_name = "OFF_KILLZONE"

        asian_sweep = "Belum Ada Sweep"
        if len(m15_bars) >= 32 and live_price > 0:
            asia_slice = m15_bars[-32:-12]
            asia_hi = max(b["high"] for b in asia_slice)
            asia_lo = min(b["low"] for b in asia_slice)
            recent_hi = max(b["high"] for b in m15_bars[-8:])
            recent_lo = min(b["low"] for b in m15_bars[-8:])
            if recent_lo < asia_lo and live_price > asia_lo:
                asian_sweep = f"Bullish Judas Sweep Asian Low ({round(asia_lo, 2)})"
            elif recent_hi > asia_hi and live_price < asia_hi:
                asian_sweep = f"Bearish Judas Sweep Asian High ({round(asia_hi, 2)})"

        return {
            "killzone": kz_name,
            "is_prime_killzone": is_prime,
            "asian_sweep": asian_sweep,
        }

    def _fetch_orderbook_heatmap(self, symbol: str, live_price: float) -> dict:
        if "BTC" not in symbol.upper() or live_price <= 0:
            return {"bid_wall": 0.0, "ask_wall": 0.0, "ob_imbalance": 0.0}

        raw_bids, raw_asks = [], []
        try:
            url = "https://api.binance.com/api/v3/depth?symbol=BTCUSDT&limit=100"
            r = requests.get(url, timeout=4)
            if r.status_code == 200:
                data = r.json()
                raw_bids = data.get("bids", [])
                raw_asks = data.get("asks", [])
        except Exception:
            pass

        if not raw_bids or not raw_asks:
            try:
                okx_url = "https://www.okx.com/api/v5/market/books?instId=BTC-USDT&sz=100"
                r_okx = requests.get(okx_url, timeout=4)
                if r_okx.status_code == 200:
                    book = (r_okx.json().get("data") or [{}])[0]
                    raw_bids = book.get("bids", [])
                    raw_asks = book.get("asks", [])
            except Exception:
                pass

        if raw_bids and raw_asks:
            bids = [(float(b[0]), float(b[1])) for b in raw_bids if float(b[0]) < live_price]
            asks = [(float(a[0]), float(a[1])) for a in raw_asks if float(a[0]) > live_price]
            total_bid = sum(q for _, q in bids)
            total_ask = sum(q for _, q in asks)
            denom = total_bid + total_ask
            imbalance = round((total_bid - total_ask) / denom, 3) if denom > 0 else 0.0
            best_bid_wall = max(bids, key=lambda x: x[1])[0] if bids else 0.0
            best_ask_wall = max(asks, key=lambda x: x[1])[0] if asks else 0.0
            return {
                "bid_wall": round(best_bid_wall, 2),
                "ask_wall": round(best_ask_wall, 2),
                "ob_imbalance": imbalance,
            }

        return {"bid_wall": 0.0, "ask_wall": 0.0, "ob_imbalance": 0.0}

    def _compute_orderflow_and_quant(self, recent: list[dict]) -> dict:
        deltas = []
        vols = []
        typicals = []
        pv_sum = 0.0
        vol_sum = 0.0

        for b in recent:
            hi, lo, cl = b["high"], b["low"], b["close"]
            vol = max(b.get("volume", 0.0), 1.0)
            rng = max(hi - lo, 1e-6)
            delta = vol * (((cl - lo) - (hi - cl)) / rng)
            deltas.append(delta)
            vols.append(vol)
            typical = (hi + lo + cl) / 3.0
            typicals.append(typical)
            pv_sum += typical * vol
            vol_sum += vol

        cvd = sum(deltas)
        last_delta = deltas[-1]
        vwap = (pv_sum / vol_sum) if vol_sum > 0 else recent[-1]["close"]

        var_p = sum((t - vwap) ** 2 for t in typicals) / max(len(typicals), 1)
        std_p = math.sqrt(var_p) if var_p > 0 else 1e-6
        vwap_z = round((recent[-1]["close"] - vwap) / std_p, 2)

        mean_v = sum(vols) / max(len(vols), 1)
        var_v = sum((v - mean_v) ** 2 for v in vols) / max(len(vols), 1)
        std_v = math.sqrt(var_v) if var_v > 0 else 1.0
        vol_zscore = round((vols[-1] - mean_v) / std_v, 2)

        last = recent[-1]
        prev = recent[-2]
        prev2 = recent[-3] if len(recent) >= 3 else prev
        body = abs(last["close"] - last["open"])
        rng = max(last["high"] - last["low"], 1e-6)
        upper_wick = last["high"] - max(last["open"], last["close"])
        lower_wick = min(last["open"], last["close"]) - last["low"]
        body_ratio = body / rng

        bull_absorption = (vol_zscore >= 1.1) and (body_ratio <= 0.42) and (lower_wick >= body * 1.4) and (last["close"] >= prev["low"])
        bear_absorption = (vol_zscore >= 1.1) and (body_ratio <= 0.42) and (upper_wick >= body * 1.4) and (last["close"] <= prev["high"])
        absorption = bool(bull_absorption or bear_absorption or ((vol_zscore >= 1.3) and (body_ratio < 0.32)))

        pa_signal = "NEUTRAL"
        close_confirmed = False
        if (
            last["close"] > last["open"]
            and prev["close"] < prev["open"]
            and last["close"] > prev["high"]
            and last["open"] <= prev["close"]
        ):
            pa_signal = "BULLISH_ENGULFING_CLOSE"
            close_confirmed = True
        elif (
            last["close"] < last["open"]
            and prev["close"] > prev["open"]
            and last["close"] < prev["low"]
            and last["open"] >= prev["close"]
        ):
            pa_signal = "BEARISH_ENGULFING_CLOSE"
            close_confirmed = True
        elif lower_wick >= (body * 2.2) and body_ratio <= 0.30 and lower_wick > upper_wick and last["close"] > prev["close"]:
            pa_signal = "BULLISH_PINBAR_CLOSE"
            close_confirmed = True
        elif upper_wick >= (body * 2.2) and body_ratio <= 0.30 and upper_wick > lower_wick and last["close"] < prev["close"]:
            pa_signal = "BEARISH_PINBAR_CLOSE"
            close_confirmed = True
        elif prev2["close"] > prev["high"] and last["low"] <= prev["high"] and last["close"] > prev["high"]:
            pa_signal = "BULLISH_BREAKOUT_RETEST_CLOSE"
            close_confirmed = True
        elif prev2["close"] < prev["low"] and last["high"] >= prev["low"] and last["close"] < prev["low"]:
            pa_signal = "BEARISH_BREAKOUT_RETEST_CLOSE"
            close_confirmed = True

        return {
            "cvd": cvd,
            "last_delta": last_delta,
            "vwap": round(vwap, 2),
            "vwap_z": vwap_z,
            "vol_zscore": vol_zscore,
            "absorption": absorption,
            "bull_absorption": bull_absorption,
            "bear_absorption": bear_absorption,
            "pa_signal": pa_signal,
            "close_confirmed": close_confirmed,
        }

    def _extract_unmitigated_pois(self, scan_bars: list[dict], atr: float, tf_name: str) -> dict:
        last_close = scan_bars[-1]["close"]
        bull_pois = []
        bear_pois = []

        for i in range(len(scan_bars) - 2, 1, -1):
            c_base = scan_bars[i - 1]
            c_imp = scan_bars[i]
            c_next = scan_bars[i + 1]
            imp_body = abs(c_imp["close"] - c_imp["open"])
            after_slice = scan_bars[i + 1 :]

            if c_imp["close"] > c_imp["open"] and imp_body >= max(atr * 1.05, 1e-6):
                zone_top = max(c_base["open"], c_base["close"])
                zone_bot = c_base["low"]
                ce_50 = round((zone_top + zone_bot) / 2.0, 2)
                min_after = min(b["low"] for b in after_slice)
                if min_after >= zone_bot and last_close >= zone_bot:
                    bull_pois.append(
                        {
                            "price": ce_50,
                            "ce_50": ce_50,
                            "zone_top": round(zone_top, 2),
                            "zone_bot": round(zone_bot, 2),
                            "label": f"50% CE OB/Demand {tf_name}",
                            "priority": 1,
                        }
                    )
                elif min_after < zone_bot and last_close < zone_bot:
                    bear_pois.append(
                        {
                            "price": ce_50,
                            "ce_50": ce_50,
                            "zone_top": round(zone_top, 2),
                            "zone_bot": round(zone_bot, 2),
                            "label": f"50% CE Bearish Breaker {tf_name}",
                            "priority": 2,
                        }
                    )

            if c_next["low"] > c_base["high"]:
                fvg_top = c_next["low"]
                fvg_bot = c_base["high"]
                ce_fvg = round((fvg_top + fvg_bot) / 2.0, 2)
                min_after = min(b["low"] for b in after_slice)
                if min_after >= fvg_bot and last_close >= fvg_bot:
                    bull_pois.append(
                        {
                            "price": ce_fvg,
                            "ce_50": ce_fvg,
                            "zone_top": round(fvg_top, 2),
                            "zone_bot": round(fvg_bot, 2),
                            "label": f"50% CE FVG {tf_name}",
                            "priority": 2,
                        }
                    )

            if c_imp["close"] < c_imp["open"] and imp_body >= max(atr * 1.05, 1e-6):
                zone_bot = min(c_base["open"], c_base["close"])
                zone_top = c_base["high"]
                ce_50 = round((zone_top + zone_bot) / 2.0, 2)
                max_after = max(b["high"] for b in after_slice)
                if max_after <= zone_top and last_close <= zone_top:
                    bear_pois.append(
                        {
                            "price": ce_50,
                            "ce_50": ce_50,
                            "zone_top": round(zone_top, 2),
                            "zone_bot": round(zone_bot, 2),
                            "label": f"50% CE OB/Supply {tf_name}",
                            "priority": 1,
                        }
                    )
                elif max_after > zone_top and last_close > zone_top:
                    bull_pois.append(
                        {
                            "price": ce_50,
                            "ce_50": ce_50,
                            "zone_top": round(zone_top, 2),
                            "zone_bot": round(zone_bot, 2),
                            "label": f"50% CE Bullish Breaker {tf_name}",
                            "priority": 2,
                        }
                    )

            if c_next["high"] < c_base["low"]:
                fvg_top = c_base["low"]
                fvg_bot = c_next["high"]
                ce_fvg = round((fvg_top + fvg_bot) / 2.0, 2)
                max_after = max(b["high"] for b in after_slice)
                if max_after <= fvg_top and last_close <= fvg_top:
                    bear_pois.append(
                        {
                            "price": ce_fvg,
                            "ce_50": ce_fvg,
                            "zone_top": round(fvg_top, 2),
                            "zone_bot": round(fvg_bot, 2),
                            "label": f"50% CE FVG {tf_name}",
                            "priority": 2,
                        }
                    )

        mid_idx = len(scan_bars) // 2
        early_high = max(b["high"] for b in scan_bars[:mid_idx])
        early_low = min(b["low"] for b in scan_bars[:mid_idx])
        if last_close > early_high:
            bull_pois.append(
                {
                    "price": round(early_high, 2),
                    "ce_50": round(early_high - atr * 0.10, 2),
                    "zone_top": round(early_high + atr * 0.15, 2),
                    "zone_bot": round(early_high - atr * 0.35, 2),
                    "label": f"RBS Flip Retest {tf_name}",
                    "priority": 3,
                }
            )
        if last_close < early_low:
            bear_pois.append(
                {
                    "price": round(early_low, 2),
                    "ce_50": round(early_low + atr * 0.10, 2),
                    "zone_top": round(early_low + atr * 0.35, 2),
                    "zone_bot": round(early_low - atr * 0.15, 2),
                    "label": f"SBR Flip Retest {tf_name}",
                    "priority": 3,
                }
            )

        swing_high = max(b["high"] for b in scan_bars)
        swing_low = min(b["low"] for b in scan_bars)
        leg = max(swing_high - swing_low, 1e-6)
        equilibrium = round((swing_high + swing_low) / 2.0, 2)
        dealing_zone = "DISCOUNT" if last_close <= equilibrium else "PREMIUM"

        fib_ote_bull = round(swing_high - (0.705 * leg), 2)
        fib_ote_bear = round(swing_low + (0.705 * leg), 2)

        if swing_low < fib_ote_bull < last_close:
            bull_pois.append(
                {
                    "price": fib_ote_bull,
                    "ce_50": fib_ote_bull,
                    "zone_top": round(swing_high - (0.618 * leg), 2),
                    "zone_bot": round(swing_high - (0.786 * leg), 2),
                    "label": f"Fib OTE 0.705 {tf_name}",
                    "priority": 4,
                }
            )
        if last_close < fib_ote_bear < swing_high:
            bear_pois.append(
                {
                    "price": fib_ote_bear,
                    "ce_50": fib_ote_bear,
                    "zone_top": round(swing_low + (0.786 * leg), 2),
                    "zone_bot": round(swing_low + (0.618 * leg), 2),
                    "label": f"Fib OTE 0.705 {tf_name}",
                    "priority": 4,
                }
            )

        tol = max(atr * 0.25, last_close * 0.0005)
        eqh_pool, eql_pool = 0.0, 0.0
        highs = [b["high"] for b in scan_bars[:-1]]
        lows = [b["low"] for b in scan_bars[:-1]]
        for idx_h in range(len(highs) - 1, 0, -1):
            if highs[idx_h] > last_close and abs(highs[idx_h] - highs[idx_h - 1]) <= tol:
                eqh_pool = round(max(highs[idx_h], highs[idx_h - 1]), 2)
                break
        for idx_l in range(len(lows) - 1, 0, -1):
            if lows[idx_l] < last_close and abs(lows[idx_l] - lows[idx_l - 1]) <= tol:
                eql_pool = round(min(lows[idx_l], lows[idx_l - 1]), 2)
                break

        return {
            "bull_pois": bull_pois,
            "bear_pois": bear_pois,
            "eqh_pool": eqh_pool,
            "eql_pool": eql_pool,
            "swing_high": round(swing_high, 2),
            "swing_low": round(swing_low, 2),
            "equilibrium": equilibrium,
            "dealing_zone": dealing_zone,
        }

    def _analyze_tf_structure(self, bars: list[dict], fallback_bias: str, tf_name: str) -> dict:
        if len(bars) < 15:
            return {
                "is_fallback": True,
                "bias": "NEUTRAL",
                "swing_high": 0.0,
                "swing_low": 0.0,
                "equilibrium": 0.0,
                "dealing_zone": "NEUTRAL",
                "atr": 0.0,
                "bull_pois": [],
                "bear_pois": [],
                "eqh_pool": 0.0,
                "eql_pool": 0.0,
                "cvd": 0.0,
                "last_delta": 0.0,
                "vwap": 0.0,
                "vwap_z": 0.0,
                "vol_zscore": 0.0,
                "absorption": False,
                "bull_absorption": False,
                "bear_absorption": False,
                "pa_signal": "NEUTRAL",
                "close_confirmed": False,
                "has_sweep_mss": False,
                "has_displacement": False,
                "has_vol_breakout": False,
                "active_strategy_tag": "INSUFFICIENT_BARS",
                "sweep_tag": "INSUFFICIENT_BARS",
            }

        recent = bars[-24:]
        scan_window = bars[-75:] if tf_name in ("H1", "H4", "D1", "W1", "1MON") else bars[-45:]
        last_close = recent[-1]["close"]

        trs = []
        for i in range(1, len(recent)):
            hi = recent[i]["high"]
            lo = recent[i]["low"]
            prev_c = recent[i - 1]["close"]
            trs.append(max(hi - lo, abs(hi - prev_c), abs(lo - prev_c)))
        atr = sum(trs[-14:]) / max(len(trs[-14:]), 1)

        ema_fast = sum(b["close"] for b in bars[-9:]) / 9.0
        ema_slow = sum(b["close"] for b in bars[-21:]) / min(len(bars), 21)

        qf = self._compute_orderflow_and_quant(recent)
        pois = self._extract_unmitigated_pois(scan_window, atr, tf_name)

        prev_high = max(b["high"] for b in recent[-12:-2])
        prev_low = min(b["low"] for b in recent[-12:-2])
        last_high = recent[-1]["high"]
        last_low = recent[-1]["low"]
        last_body = abs(recent[-1]["close"] - recent[-1]["open"])
        has_displacement = last_body >= max(atr * 1.15, 1e-6)

        has_sweep_mss = False
        has_vol_breakout = False
        active_strategy_tag = "Strat-2: MCP Pullback"
        sweep_tag = "BOS + Structural POI"

        if last_low < prev_low and last_close > prev_low and (has_displacement or qf["close_confirmed"]):
            bias = "BULLISH"
            has_sweep_mss = True
            active_strategy_tag = "Strat-1: Orderflow + SSL Sweep + Shift"
            sweep_tag = "SSL Sweep + Bullish MSS" + (" + Absorption" if qf["absorption"] else "")
        elif last_high > prev_high and last_close < prev_high and (has_displacement or qf["close_confirmed"]):
            bias = "BEARISH"
            has_sweep_mss = True
            active_strategy_tag = "Strat-1: Orderflow + BSL Sweep + Shift"
            sweep_tag = "BSL Sweep + Bearish MSS" + (" + Absorption" if qf["absorption"] else "")
        elif last_close > prev_high and qf["vol_zscore"] >= 1.5 and qf["cvd"] > 0:
            bias = "BULLISH"
            has_vol_breakout = True
            active_strategy_tag = f"Strat-3: Vol Breakout (Z={qf['vol_zscore']})"
            sweep_tag = "Bullish Volume Breakout + Positive CVD"
        elif last_close < prev_low and qf["vol_zscore"] >= 1.5 and qf["cvd"] < 0:
            bias = "BEARISH"
            has_vol_breakout = True
            active_strategy_tag = f"Strat-3: Vol Breakout (Z={qf['vol_zscore']})"
            sweep_tag = "Bearish Volume Breakout + Negative CVD"
        elif (ema_fast > ema_slow and last_close >= qf["vwap"]) or (qf["cvd"] > 0 and last_close > recent[0]["close"]):
            bias = "BULLISH"
            active_strategy_tag = f"Strat-2: MCP Bullish ({pois['dealing_zone']})"
            sweep_tag = "Bullish BOS + Positive CVD"
        elif (ema_fast < ema_slow and last_close <= qf["vwap"]) or (qf["cvd"] < 0 and last_close < recent[0]["close"]):
            bias = "BEARISH"
            active_strategy_tag = f"Strat-2: MCP Bearish ({pois['dealing_zone']})"
            sweep_tag = "Bearish BOS + Negative CVD"
        else:
            # Jangan paksa mewarisi fallback_bias saat struktur candle sebenarnya choppy/netral
            bias = "NEUTRAL"
            active_strategy_tag = "NO_CLEAR_STRUCTURE"
            sweep_tag = "Ranging / Choppy (Neutral)"

        return {
            "is_fallback": False,
            "bias": bias,
            "atr": atr,
            "has_sweep_mss": has_sweep_mss,
            "has_displacement": has_displacement,
            "has_vol_breakout": has_vol_breakout,
            "active_strategy_tag": active_strategy_tag,
            "sweep_tag": sweep_tag,
            **qf,
            **pois,
        }

    def _has_h1_h4_conflict(self, tf_stats: dict) -> tuple[bool, str]:
        h1_bias = tf_stats.get("H1", {}).get("bias", "NEUTRAL")
        h4_bias = tf_stats.get("H4", {}).get("bias", "NEUTRAL")
        if {h1_bias, h4_bias} == {"BULLISH", "BEARISH"}:
            return True, f"CONFLICT_H1_{h1_bias}_VS_H4_{h4_bias}"
        return False, "ALIGNED_OR_NEUTRAL"

    def _get_horizon_bounds(self, symbol: str, horizon_mode: str, live_price: float) -> tuple[float, float, float]:
        is_xau = "XAU" in symbol.upper()
        if is_xau:
            if horizon_mode == "SCALP":
                return (4.0, 6.0, live_price * 0.0055)
            if horizon_mode == "INTRADAY":
                return (6.0, 9.0, live_price * 0.0140)
            if horizon_mode == "SWING":
                return (15.0, 30.0, live_price * 0.0900)
            return (15.0, 30.0, live_price * 0.2200)

        if horizon_mode == "SCALP":
            return (live_price * 0.0035, live_price * 0.0065, live_price * 0.0150)
        if horizon_mode == "INTRADAY":
            return (live_price * 0.0065, live_price * 0.0120, live_price * 0.0320)
        if horizon_mode == "SWING":
            return (live_price * 0.0150, live_price * 0.0280, live_price * 0.1800)
        return (live_price * 0.0150, live_price * 0.0280, live_price * 0.4200)

    def _detect_macro_extreme_convergence(
        self, direction: str, live_price: float, tf_stats: dict
    ) -> dict | None:
        is_buy = "BUY" in direction
        for macro_tf in ("1MON", "W1", "D1"):
            st = tf_stats.get(macro_tf, {})
            if not st.get("has_sweep_mss"):
                continue
            pool = st.get("bull_pois", []) if is_buy else st.get("bear_pois", [])
            for poi in pool:
                dist_pct = abs(live_price - poi["price"]) / max(live_price, 1e-9)
                if dist_pct <= 0.012:
                    return {
                        "price": poi["price"],
                        "zone_top": poi["zone_top"],
                        "zone_bot": poi["zone_bot"],
                        "label": f"MACRO BOTTOM/TOP CONVERGENCE ({poi['label']})",
                    }
        return None

    def _select_structural_poi_and_sl(
        self,
        symbol: str,
        direction: str,
        live_price: float,
        horizon_mode: str,
        poi_tfs: list[str],
        tf_stats: dict,
        ob_heatmap: dict,
    ) -> dict:
        is_buy = "BUY" in direction
        min_sl, max_sl, max_pullback = self._get_horizon_bounds(symbol, horizon_mode, live_price)

        macro_conv = self._detect_macro_extreme_convergence(direction, live_price, tf_stats)
        if macro_conv is not None:
            chosen_poi = macro_conv
        else:
            candidates = []
            for tf in poi_tfs:
                st = tf_stats.get(tf, {})
                pool = st.get("bull_pois", []) if is_buy else st.get("bear_pois", [])
                for poi in pool:
                    px = float(poi.get("ce_50") or poi["price"])
                    dist = (live_price - px) if is_buy else (px - live_price)
                    min_dist = -(tf_stats.get("M5", {}).get("atr", 0.0) * 0.35) if horizon_mode in ("SCALP", "INTRADAY") else 0.0
                    if min_dist <= dist <= max_pullback:
                        if is_buy:
                            est_sl_dist = (px - float(poi["zone_bot"])) + (min_sl * 0.35)
                        else:
                            est_sl_dist = (float(poi["zone_top"]) - px) + (min_sl * 0.35)
                        if est_sl_dist <= (max_sl * 1.15):
                            candidates.append((poi["priority"], abs(dist), {**poi, "price": px}))

            if horizon_mode in ("SCALP", "INTRADAY"):
                wall_lvl = ob_heatmap.get("bid_wall", 0.0) if is_buy else ob_heatmap.get("ask_wall", 0.0)
                if wall_lvl > 0:
                    dist_w = (live_price - wall_lvl) if is_buy else (wall_lvl - live_price)
                    if 0.0 <= dist_w <= max_pullback:
                        candidates.append(
                            (
                                2,
                                abs(dist_w),
                                {
                                    "price": wall_lvl,
                                    "zone_top": wall_lvl + (min_sl * 0.25),
                                    "zone_bot": wall_lvl - (min_sl * 0.25),
                                    "label": f"L2 Orderbook Wall ({poi_tfs[0]})",
                                },
                            )
                        )

            if not candidates:
                return {
                    "poi_verified": False,
                    "entry": 0.0,
                    "sl": 0.0,
                    "sl_dist": 0.0,
                    "poi_label": f"WAIT_STRUCTURE (Belum Ada 50% CE OB/FVG/OTE Valid {'/'.join(poi_tfs)})",
                }

            if horizon_mode in ("SWING", "HOLD"):
                candidates.sort(key=lambda x: (x[0], -x[1]))
            else:
                candidates.sort(key=lambda x: (x[0], x[1]))
            chosen_poi = candidates[0][2]

        entry = round(float(chosen_poi["price"]), 2)
        buffer = min_sl * 0.35
        if is_buy:
            raw_sl_dist = (entry - float(chosen_poi["zone_bot"])) + buffer
        else:
            raw_sl_dist = (float(chosen_poi["zone_top"]) - entry) + buffer

        sl_dist = round(max(min_sl, min(raw_sl_dist, max_sl)), 2)
        sl = round(entry - sl_dist, 2) if is_buy else round(entry + sl_dist, 2)

        return {
            "poi_verified": True,
            "entry": entry,
            "sl": sl,
            "sl_dist": sl_dist,
            "poi_label": chosen_poi["label"],
        }

    def _evaluate_micro_m1_m5_trigger(
        self, direction: str, live_price: float, entry: float, sl: float, tf_stats: dict
    ) -> dict:
        is_buy = "BUY" in direction
        target_bias = "BULLISH" if is_buy else "BEARISH"
        m1 = tf_stats.get("M1", {})
        m5 = tf_stats.get("M5", {})
        m5_atr = max(float(m5.get("atr", 0.0)), live_price * 0.0005)

        sl_breached = (live_price <= sl) if is_buy else (live_price >= sl)
        if sl_breached:
            return {
                "micro_confirmed": False,
                "invalidated": True,
                "micro_status": "INVALIDATED_SL_BREACHED (Batal Entry - Struktur Tertembus)",
            }

        near_poi = abs(live_price - entry) <= (m5_atr * 2.2)
        ltf_shift = bool(
            (m1.get("has_sweep_mss") and m1.get("bias") == target_bias)
            or (m5.get("has_sweep_mss") and m5.get("bias") == target_bias)
        )
        ltf_displacement = bool(
            (m1.get("has_displacement") and m1.get("bias") == target_bias)
            or (m5.get("has_displacement") and m5.get("bias") == target_bias)
        )
        candle_close_ok = bool(
            (m5.get("close_confirmed") and ((is_buy and "BULLISH" in str(m5.get("pa_signal", ""))) or (not is_buy and "BEARISH" in str(m5.get("pa_signal", "")))))
            or (m1.get("close_confirmed") and ((is_buy and "BULLISH" in str(m1.get("pa_signal", ""))) or (not is_buy and "BEARISH" in str(m1.get("pa_signal", "")))))
        )
        absorption_ok = bool(
            (is_buy and (m1.get("bull_absorption") or m5.get("bull_absorption") or (m1.get("absorption") and m1.get("cvd", 0.0) >= 0)))
            or (not is_buy and (m1.get("bear_absorption") or m5.get("bear_absorption") or (m1.get("absorption") and m1.get("cvd", 0.0) <= 0)))
        )

        if near_poi and (ltf_shift or ltf_displacement) and (candle_close_ok or absorption_ok):
            tag = m5.get("pa_signal") if m5.get("close_confirmed") else ("ABSORPTION_SWEEP" if absorption_ok else "LTF_SHIFT_DISP")
            return {
                "micro_confirmed": True,
                "invalidated": False,
                "micro_status": f"SNIPER_TRIGGERED_M1_M5 ({tag})",
            }
        if near_poi:
            return {
                "micro_confirmed": False,
                "invalidated": False,
                "micro_status": "AT_POI_WAIT_LTF_SHIFT_CLOSE (Tunggu Inducement/Shift + Close/Absorption M1-M5)",
            }
        return {
            "micro_confirmed": False,
            "invalidated": False,
            "micro_status": "LIMIT_50CE_OTE_RESTING (Limit Order Menunggu Retrace ke Zona POI)",
        }

    def _build_horizon_setup(
        self,
        symbol: str,
        live_price: float,
        tf_group: list[str],
        anchor_tfs: list[str],
        poi_tfs: list[str],
        horizon_mode: str,
        tf_stats: dict,
        macro_bias: str,
        ob_heatmap: dict,
        extra_intel: dict,
    ) -> dict:
        rr_map = {
            "SCALP": (1.5, 2.5, 4.0),
            "INTRADAY": (1.5, 3.0, 5.0),
            "SWING": (2.0, 4.5, 8.0),
            "HOLD": (2.5, 5.5, 10.0),
        }
        rr_tp1, rr_tp2, rr_tp3 = rr_map.get(horizon_mode, (1.5, 3.0, 5.0))

        chain_tokens = [
            f"{tf}{'↑' if tf_stats[tf]['bias'] == 'BULLISH' else ('↓' if tf_stats[tf]['bias'] == 'BEARISH' else '→')}"
            for tf in tf_group
        ]
        lead_anchor = anchor_tfs[-1]
        anchor_st = tf_stats[lead_anchor]
        smt_lbl = extra_intel.get("smt", {}).get("smt_label", "SMT Netral")
        kz_lbl = extra_intel.get("kz", {}).get("killzone", "ACTIVE")
        hybrid_tag = f"{anchor_st.get('active_strategy_tag', 'MCP')} | Zone:{anchor_st.get('dealing_zone', 'EQ')}"

        def _make_wait_response(wait_reason: str, aligned_num: int = 0) -> dict:
            return {
                "horizon_mode": horizon_mode,
                "status": "WAIT_STRUCTURE",
                "poi_verified": False,
                "micro_confirmed": False,
                "invalidated": False,
                "micro_status": "WAIT_STRUCTURE_ALIGNMENT",
                "hybrid_strategy": hybrid_tag,
                "direction": "WAIT",
                "rr": f"1 : {rr_tp2} (TP2) / 1 : {rr_tp3} (TP3)",
                "tf_chain": " ".join(chain_tokens),
                "aligned_count": f"{aligned_num}/{len(tf_group)} TF",
                "entry": 0.0,
                "sl": 0.0,
                "tp1": 0.0,
                "tp2": 0.0,
                "tp3": 0.0,
                "reason": (
                    f"[{hybrid_tag}] {smt_lbl} | {kz_lbl} | "
                    f"Status: WAIT_STRUCTURE ({wait_reason})"
                ),
            }

        # 1. Blokir mutlak jika H1 dan H4 berlawanan arah (untuk SCALP & INTRADAY)
        h1_h4_conflict, conflict_tag = self._has_h1_h4_conflict(tf_stats)
        if horizon_mode in ("SCALP", "INTRADAY") and h1_h4_conflict:
            return _make_wait_response(f"H1 & H4 Berlawanan Arah ({conflict_tag}) - Dilarang Paksa Entry")

        # 2. Anchor TFs wajib satu suara (tidak boleh berlawanan atau netral semua)
        anchor_bull = sum(1 for tf in anchor_tfs if tf_stats[tf]["bias"] == "BULLISH")
        anchor_bear = sum(1 for tf in anchor_tfs if tf_stats[tf]["bias"] == "BEARISH")

        if anchor_bull > 0 and anchor_bear > 0:
            return _make_wait_response(
                f"Anchor TF ({'/'.join(anchor_tfs)}) Bentrok ({anchor_bull} Bull vs {anchor_bear} Bear)"
            )
        if anchor_bull == 0 and anchor_bear == 0:
            return _make_wait_response(
                f"Anchor TF ({'/'.join(anchor_tfs)}) Belum Ada Arah Jelas (NEUTRAL)"
            )

        if anchor_bull > 0:
            direction = "BUY LIMIT (SNIPER)"
            target_bias = "BULLISH"
        else:
            direction = "SELL LIMIT (SNIPER)"
            target_bias = "BEARISH"

        # 3. Untuk SCALP, dilarang melawan tren H4 jika H4 sudah punya arah tegas
        h4_bias = tf_stats.get("H4", {}).get("bias", "NEUTRAL")
        if horizon_mode == "SCALP" and h4_bias in ("BULLISH", "BEARISH") and h4_bias != target_bias:
            return _make_wait_response(f"M15 ({target_bias}) Melawan Struktur H4 ({h4_bias})")

        aligned = sum(1 for tf in tf_group if tf_stats[tf]["bias"] == target_bias)

        poi_res = self._select_structural_poi_and_sl(
            symbol=symbol,
            direction=direction,
            live_price=live_price,
            horizon_mode=horizon_mode,
            poi_tfs=poi_tfs,
            tf_stats=tf_stats,
            ob_heatmap=ob_heatmap,
        )

        m1_st = tf_stats["M1"]
        abs_tag = "ABS:YES" if (m1_st.get("absorption") or tf_stats.get("M5", {}).get("absorption")) else "ABS:NO"
        of_tag = f"CVD:{'POS' if m1_st['cvd'] >= 0 else 'NEG'} {abs_tag} VWAP_Z:{m1_st['vwap_z']}"

        if not poi_res["poi_verified"]:
            return _make_wait_response(f"{poi_res['poi_label']} ({aligned}/{len(tf_group)} TF)", aligned_num=aligned)

        entry = poi_res["entry"]
        sl = poi_res["sl"]
        sl_dist = poi_res["sl_dist"]
        micro_gate = self._evaluate_micro_m1_m5_trigger(direction, live_price, entry, sl, tf_stats)

        lead_poi_data = tf_stats[poi_tfs[-1]]
        if "BUY" in direction:
            tp1 = round(entry + (sl_dist * rr_tp1), 2)
            tp2 = round(entry + (sl_dist * rr_tp2), 2)
            tp3 = round(entry + (sl_dist * rr_tp3), 2)
            liq_target = lead_poi_data.get("eqh_pool", 0.0)
            liq_note = f" | Draw Liquidity EQH: {liq_target}" if liq_target > tp1 else ""
        else:
            tp1 = round(entry - (sl_dist * rr_tp1), 2)
            tp2 = round(entry - (sl_dist * rr_tp2), 2)
            tp3 = round(entry - (sl_dist * rr_tp3), 2)
            liq_target = lead_poi_data.get("eql_pool", 0.0)
            liq_note = f" | Draw Liquidity EQL: {liq_target}" if 0 < liq_target < tp1 else ""

        reason = (
            f"[{hybrid_tag}] Bias {lead_anchor} ({anchor_st['sweep_tag']}) | {smt_lbl} | {kz_lbl} | "
            f"Orderflow M1 ({of_tag}) | Entry: {poi_res['poi_label']} | Gate: {micro_gate['micro_status']}{liq_note} | "
            f"Tight SL {sl_dist} pts ({aligned}/{len(tf_group)} TF)"
        )

        return {
            "horizon_mode": horizon_mode,
            "status": "INVALIDATED" if micro_gate.get("invalidated") else "ACTIVE_SNIPER_SETUP",
            "poi_verified": True,
            "micro_confirmed": micro_gate["micro_confirmed"],
            "invalidated": micro_gate.get("invalidated", False),
            "micro_status": micro_gate["micro_status"],
            "hybrid_strategy": hybrid_tag,
            "direction": direction,
            "rr": f"1 : {rr_tp2} (TP2) / 1 : {rr_tp3} (TP3)",
            "tf_chain": " ".join(chain_tokens),
            "aligned_count": f"{aligned}/{len(tf_group)} TF",
            "entry": entry,
            "sl": sl,
            "tp1": tp1,
            "tp2": tp2,
            "tp3": tp3,
            "reason": reason,
        }

    def build_cascade_setups(self, symbol: str, feeds, macro_bias: str) -> dict:
        self._cycle_ohlc_cache.clear()
        meta = feeds.get_live_price_with_meta(symbol)
        live_price = float(meta.get("price", 0.0))
        price_source = meta.get("source", "Live")

        tf_stats = {}
        mtf_ladder = {}
        raw_m15_bars = []
        for tf in self.TF_ORDER:
            bars = self._fetch_ohlc_series(symbol, tf)
            if tf == "M15":
                raw_m15_bars = bars
            st = self._analyze_tf_structure(bars, macro_bias, tf)
            tf_stats[tf] = st
            mtf_ladder[tf] = st["bias"]

        ob_heatmap = self._fetch_orderbook_heatmap(symbol, live_price)
        smt_info = self._detect_smt_divergence(symbol, raw_m15_bars)
        deriv_info = self._fetch_derivatives_matrix(symbol, raw_m15_bars)
        kz_info = self._evaluate_killzone_and_asian_sweep(raw_m15_bars, live_price)

        extra_intel = {"smt": smt_info, "deriv": deriv_info, "kz": kz_info}
        self.asset_telemetry[symbol.upper()] = {
            **extra_intel,
            "vwap_z_m15": tf_stats.get("M15", {}).get("vwap_z", 0.0),
        }

        if live_price <= 0:
            return {
                "symbol": symbol,
                "live_price": 0.0,
                "price_source": price_source,
                "mtf_ladder": mtf_ladder,
                "tf_stats": tf_stats,
                "ob_heatmap": ob_heatmap,
                "quant_telemetry": self.asset_telemetry[symbol.upper()],
                "setups": {},
            }

        swing_setup = self._build_horizon_setup(
            symbol=symbol,
            live_price=live_price,
            tf_group=["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1"],
            anchor_tfs=["D1", "W1"],
            poi_tfs=["D1", "W1"],
            horizon_mode="SWING",
            tf_stats=tf_stats,
            macro_bias=macro_bias,
            ob_heatmap=ob_heatmap,
            extra_intel=extra_intel,
        )
        hold_setup = self._build_horizon_setup(
            symbol=symbol,
            live_price=live_price,
            tf_group=["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "1MON"],
            anchor_tfs=["W1", "1MON"],
            poi_tfs=["W1", "1MON"],
            horizon_mode="HOLD",
            tf_stats=tf_stats,
            macro_bias=macro_bias,
            ob_heatmap=ob_heatmap,
            extra_intel=extra_intel,
        )

        setups = {
            "SESI / SCALP (M1-M5-M15)": self._build_horizon_setup(
                symbol=symbol,
                live_price=live_price,
                tf_group=["M1", "M5", "M15"],
                anchor_tfs=["M15"],
                poi_tfs=["M5", "M15"],
                horizon_mode="SCALP",
                tf_stats=tf_stats,
                macro_bias=macro_bias,
                ob_heatmap=ob_heatmap,
                extra_intel=extra_intel,
            ),
            "INTRADAY (M1-M5-M15-M30-H1-H4)": self._build_horizon_setup(
                symbol=symbol,
                live_price=live_price,
                tf_group=["M1", "M5", "M15", "M30", "H1", "H4"],
                anchor_tfs=["H1", "H4"],
                poi_tfs=["M30", "H1", "H4"],
                horizon_mode="INTRADAY",
                tf_stats=tf_stats,
                macro_bias=macro_bias,
                ob_heatmap=ob_heatmap,
                extra_intel=extra_intel,
            ),
            "SWING (M1-M5-M15-M30-H1-H4-D1-W1)": swing_setup,
            "HOLD / POSITION (M1-M5-M15-M30-H1-H4-D1-W1-1MON)": hold_setup,
        }

        return {
            "symbol": symbol,
            "live_price": live_price,
            "price_source": price_source,
            "mtf_ladder": mtf_ladder,
            "tf_stats": tf_stats,
            "ob_heatmap": ob_heatmap,
            "quant_telemetry": self.asset_telemetry[symbol.upper()],
            "setups": setups,
        }

    def refine_setups_with_flagship_ai(self, symbol: str, raw_bundle: dict, intel: dict, ai_router) -> tuple[dict, str]:
        setups = raw_bundle.get("setups", {})
        target_setup = setups.get("INTRADAY (M1-M5-M15-M30-H1-H4)")
        if not target_setup or not target_setup.get("poi_verified"):
            for st in setups.values():
                if isinstance(st, dict) and st.get("poi_verified"):
                    target_setup = st
                    break

        if not target_setup or not target_setup.get("poi_verified") or ai_router is None:
            return raw_bundle, "Quant Deterministic Engine"

        q_tel = raw_bundle.get("quant_telemetry", {})
        prompt = (
            f"Audit Critical Thinking & Falsifikasi untuk {symbol} (Live: {raw_bundle.get('live_price')}). "
            f"Arah: {target_setup['direction']}, Entry: {target_setup['entry']}, SL: {target_setup['sl']}, "
            f"TP1: {target_setup['tp1']}, TP2: {target_setup['tp2']}, TP3: {target_setup['tp3']}. "
            f"SMT: {q_tel.get('smt', {}).get('smt_label', '')} | Killzone: {q_tel.get('kz', {}).get('killzone', '')} | "
            f"AsianSweep: {q_tel.get('kz', {}).get('asian_sweep', '')}. "
            f"DILARANG mengarang harga/indikator baru. Tulis 1 kalimat kritis berisi 1 syarat konfirmasi wajib dan 1 risiko jebakan utama tanpa simbol < atau >."
        )
        ai_note = None
        try:
            if hasattr(ai_router, "refine_setup"):
                ai_note = ai_router.refine_setup(prompt)
            elif hasattr(ai_router, "generate"):
                ai_note = ai_router.generate(prompt, prefer_deep_reasoning=False)
        except Exception:
            ai_note = None

        if ai_note:
            clean_note = str(ai_note).replace("<", "").replace(">", "").strip()
            target_setup["reason"] = f"{target_setup['reason']} — Critical Note: {clean_note[:220]}"

        return raw_bundle, getattr(ai_router, "active_setup_engine", "Quant Deterministic Engine")

    def calculate_confluence_score(
        self, symbol: str, intel: dict, macro_bias: str, mtf_ladder: dict | None = None
    ) -> int:
        score = 48
        sym = symbol.upper()
        macro = intel.get("macro", {})
        matrix = intel.get("matrix", {})
        dom = intel.get("crypto_dom", {})
        deriv = intel.get("deriv_onchain", {})
        ext = intel.get("extended", {})

        if mtf_ladder and macro_bias in ("BULLISH", "BEARISH"):
            aligned = sum(1 for v in mtf_ladder.values() if v == macro_bias)
            score += int((aligned / max(len(mtf_ladder), 1)) * 18)

        # Penalti skor jika H1 dan H4 berlawanan arah
        if mtf_ladder:
            h1_b = mtf_ladder.get("H1", "NEUTRAL")
            h4_b = mtf_ladder.get("H4", "NEUTRAL")
            if {h1_b, h4_b} == {"BULLISH", "BEARISH"}:
                score -= 15

        net_liq = float(macro.get("net_liquidity_b", 0.0))
        dfii10 = float(macro.get("dfii10", 0.0))
        if (macro_bias == "BULLISH" and net_liq > 0) or (macro_bias == "BEARISH" and net_liq < 0):
            score += 5
        if (macro_bias == "BULLISH" and 0 < dfii10 < 2.0) or (macro_bias == "BEARISH" and dfii10 >= 2.0):
            score += 5

        dxy = float(matrix.get("DXY", {}).get("price", 0.0))
        vix = float(matrix.get("VIX", {}).get("price", 0.0))
        us10y = float(matrix.get("US10Y", {}).get("price", 0.0))
        if dxy > 0 and ((macro_bias == "BULLISH" and dxy < 103.5) or (macro_bias == "BEARISH" and dxy >= 103.5)):
            score += 4
        if us10y > 0 and ((macro_bias == "BULLISH" and us10y < 4.25) or (macro_bias == "BEARISH" and us10y >= 4.25)):
            score += 2
        if vix > 0 and (("XAU" in sym and vix >= 18.0) or ("BTC" in sym and vix < 22.0)):
            score += 3

        q_tel = self.asset_telemetry.get(sym, {})
        smt_info = q_tel.get("smt", {})
        smt_sig = smt_info.get("smt_signal", "NEUTRAL")
        # Hindari double counting SMT XAU/XAG yang sudah diskor di Gate Anti-Manipulasi 3B
        if not smt_info.get("bonus_scored_in_gate3b", False):
            if smt_sig == macro_bias and macro_bias in ("BULLISH", "BEARISH"):
                score += 7
            elif smt_sig != "NEUTRAL" and smt_sig != macro_bias:
                score -= 6

        kz_info = q_tel.get("kz", {})
        if kz_info.get("is_prime_killzone"):
            score += 4
        elif kz_info.get("killzone") == "DEAD_ZONE_ROLLOVER":
            score -= 5
        if "Judas Sweep" in kz_info.get("asian_sweep", ""):
            score += 5

        if "BTC" in sym:
            taker_bs = float(ext.get("taker_buy_sell_ratio", 1.0))
            cb_prem = float(ext.get("coinbase_premium_pct", 0.0))
            stable_7d = float(deriv.get("stablecoin_7d_flow_b", 0.0))
            usdt_d = float(dom.get("USDT_D", 0.0))
            deriv_bias = q_tel.get("deriv", {}).get("regime_bias", "NEUTRAL")

            if (macro_bias == "BULLISH" and taker_bs >= 1.0) or (macro_bias == "BEARISH" and taker_bs < 1.0):
                score += 2
            if (macro_bias == "BULLISH" and cb_prem >= 0.0) or (macro_bias == "BEARISH" and cb_prem < 0.0):
                score += 2
            if (macro_bias == "BULLISH" and stable_7d >= 0 and usdt_d < 6.0) or (
                macro_bias == "BEARISH" and stable_7d < 0
            ):
                score += 2
            if deriv_bias == macro_bias and macro_bias in ("BULLISH", "BEARISH"):
                score += 4
        else:
            if float(ext.get("xagusd", 0.0)) > 0:
                score += 5

        return max(0, min(100, int(score)))

    def verify_setup_before_send(
        self, bundle: dict, news_blackout: bool, confluence_score: int = 75
    ) -> tuple[bool, list[str]]:
        errors = []
        live_price = float(bundle.get("live_price", 0.0))
        if live_price <= 0:
            errors.append("Harga Live Offline")

        if confluence_score < self.min_confluence_score:
            errors.append(f"Skor Konfluensi Rendah ({confluence_score}<{self.min_confluence_score})")

        if news_blackout:
            errors.append("News Merah USD Aktif (±45m)")

        tf_stats = bundle.get("tf_stats", {})
        h1_h4_conflict, conflict_tag = self._has_h1_h4_conflict(tf_stats)
        if h1_h4_conflict:
            errors.append(f"Struktur H1 & H4 Berlawanan Arah ({conflict_tag})")

        setups = bundle.get("setups", {})
        verified_setups = [
            s
            for s in setups.values()
            if isinstance(s, dict)
            and s.get("poi_verified")
            and not s.get("invalidated")
            and s.get("direction") not in ("WAIT", "", None)
        ]
        if not verified_setups:
            errors.append("Belum Ada POI Struktural Valid / Setup Masih WAIT_STRUCTURE")
            return False, errors

        intraday = setups.get("INTRADAY (M1-M5-M15-M30-H1-H4)")
        target = (
            intraday
            if (
                intraday
                and intraday.get("poi_verified")
                and not intraday.get("invalidated")
                and intraday.get("direction") not in ("WAIT", "", None)
            )
            else verified_setups[0]
        )

        entry = float(target["entry"])
        sl = float(target["sl"])
        tp1 = float(target["tp1"])
        tp2 = float(target["tp2"])
        tp3 = float(target["tp3"])
        direction = target["direction"]

        q_tel = bundle.get("quant_telemetry", {})
        vwap_z = float(q_tel.get("vwap_z_m15", 0.0))
        if "BUY" in direction and vwap_z > 2.3:
            errors.append(f"VWAP Overbought Extreme (+{vwap_z} Sigma)")
        elif "SELL" in direction and vwap_z < -2.3:
            errors.append(f"VWAP Oversold Extreme ({vwap_z} Sigma)")

        risk_dist = abs(entry - sl)
        reward_dist_tp2 = abs(tp2 - entry)
        reward_dist_tp3 = abs(tp3 - entry)
        if risk_dist <= 0 or (reward_dist_tp2 / risk_dist) < self.min_rr or (reward_dist_tp3 / risk_dist) < self.min_rr:
            errors.append(f"RR di bawah 1:{self.min_rr}")

        if "BUY" in direction:
            if not (sl < entry < tp1 < tp2 < tp3):
                errors.append("Geometri Level BUY Invalid")
        else:
            if not (sl > entry > tp1 > tp2 > tp3):
                errors.append("Geometri Level SELL Invalid")

        return len(errors) == 0, errors
