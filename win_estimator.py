import numpy as np
from arch import arch_model
from datetime import datetime, timezone
import re
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect
import json
import time
import requests
from scipy import stats

COINBASE_URL = "https://api.exchange.coinbase.com"


class EstimateUnavailable(RuntimeError):
    """Required input is missing, invalid, stale, or outside the model window."""


class WinEstimator:
    SETTLEMENT_WINDOW_SECONDS = 60
    MAX_SPOT_AGE_SECONDS = 15
    CANDLE_TTL = 120       # cache candles for 2 min
    GARCH_TTL = 300         # re-fit GARCH every 5 min

    _candle_cache = {}       # {(token, lookback_hours): (timestamp, closes)}
    _garch_cache = {}       # {token: (timestamp, sigma, df)}

    SERIES_TOKENS = {
        "KXBTC15M": "BTC",
        "KXETH15M": "ETH",
        "KXSOL15M": "SOL",
        "KXXRP15M": "XRP",
        "KXDOGE15M": "DOGE",   # was "KXDOGE15" -- missing M
        "KXZEC15M": "ZEC",
        "KXNEAR15M": "NEAR",
        "KXHYPE15M": "HYPE",
    }

    def __init__(self, kalshi_api, series):
        self.kalshi = kalshi_api
        self.session = requests.Session()
        self.series = series
        self.tag = self.SERIES_TOKENS[series]

        self.strike = None
        self.current_price = None
        self._spot_time = None
        self.market_id = None
        self.close_time = None
        self.yes_bid = None
        self.yes_ask = None

        self.refresh_market()
        self.refresh_volatility()
        self.refresh_spot()

    # --------------------------------------------------------
    # Market / spot
    # --------------------------------------------------------

    def refresh_market(self):
        markets = self.kalshi.markets(self.series)["markets"]
        now = datetime.now(timezone.utc)

        active = []
        for m in markets:
            if m.get("status") != "active":
                continue
            opens = datetime.fromisoformat(m["open_time"].replace("Z", "+00:00"))
            closes = datetime.fromisoformat(m["close_time"].replace("Z", "+00:00"))
            if opens <= now < closes:
                active.append(m)

        if not active:
            raise EstimateUnavailable("No active market found")

        m = min(active, key=lambda x: x["close_time"])
        strike = m.get("floor_strike")

        if strike is None:
            subtitle = m.get("yes_sub_title", "")
            match = re.search(r"Target price:\s*\$?([\d,]+(?:\.\d+)?)", subtitle)
            if match:
                strike = float(match.group(1).replace(",", ""))

        if strike is None:
            raise EstimateUnavailable("Strike not published yet")

        self.strike = self._positive_price(strike)
        self.market_id = m["ticker"]
        self.close_time = datetime.fromisoformat(m["close_time"].replace("Z", "+00:00"))

        bid = m.get("yes_bid_dollars")
        ask = m.get("yes_ask_dollars")
        self.yes_bid = float(bid) if bid is not None else None
        self.yes_ask = float(ask) if ask is not None else None

    @staticmethod
    def _positive_price(value):
        try:
            price = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise EstimateUnavailable("Invalid price") from exc
        if isinstance(value, bool) or not np.isfinite(price) or price <= 0:
            raise EstimateUnavailable("Invalid price")
        return price

    def _validate_spot_time(self, trade_time):
        age = (datetime.now(timezone.utc) - trade_time).total_seconds()
        if not -2 <= age <= self.MAX_SPOT_AGE_SECONDS:
            raise EstimateUnavailable("Coinbase trade timestamp is stale or in the future")

    def _parse_ticker(self, data):
        price = self._positive_price(data["price"])
        trade_time = datetime.fromisoformat(data["time"].replace("Z", "+00:00"))
        self._validate_spot_time(trade_time)
        return price, trade_time

    def _fetch_spot(self):
        product = f"{self.tag}-USD"
        try:
            url = "wss://ws-feed.exchange.coinbase.com"
            with connect(url, open_timeout=5, close_timeout=1) as ws:
                ws.send(json.dumps({
                    "type": "subscribe",
                    "product_ids": [product],
                    "channels": ["ticker"],
                }))
                deadline = time.monotonic() + 3
                while (remaining := deadline - time.monotonic()) > 0:
                    data = json.loads(ws.recv(timeout=remaining))
                    if not isinstance(data, dict) or data.get("type") == "error":
                        break
                    if data.get("type") == "ticker" and data.get("product_id") == product:
                        return self._parse_ticker(data)
        except (WebSocketException, OSError, ValueError, KeyError, TypeError,
                AttributeError, EstimateUnavailable):
            pass

        try:
            response = self.session.get(
                f"{COINBASE_URL}/products/{product}/ticker",
                timeout=5,
                allow_redirects=False,
            )
            response.raise_for_status()
            return self._parse_ticker(response.json())
        except (requests.RequestException, ValueError, KeyError, TypeError,
                AttributeError, EstimateUnavailable) as exc:
            raise EstimateUnavailable(f"No fresh Coinbase spot price for {product}") from exc

    def get_current_price(self):
        price, _ = self._fetch_spot()
        return price

    def refresh_spot(self):
        self.current_price = None
        self._spot_time = None
        self.current_price, self._spot_time = self._fetch_spot()

    # --------------------------------------------------------
    # Candles + volatility
    # --------------------------------------------------------

    def get_candles(self, lookback_hours=24):
        cache_key = (self.tag, lookback_hours)
        cached = self._candle_cache.get(cache_key)
        if cached and time.time() - cached[0] < self.CANDLE_TTL:
            return cached[1]

        end = int(time.time()) // 60 * 60
        start = end - lookback_hours * 3600

        candles = {}
        while start < end:
            batch_end = min(start + 299 * 60, end)
            start_iso = datetime.fromtimestamp(start, timezone.utc).isoformat()
            end_iso = datetime.fromtimestamp(batch_end, timezone.utc).isoformat()

            response = self.session.get(
                COINBASE_URL + f"/products/{self.tag}-USD/candles",
                params={"granularity": 60, "start": start_iso, "end": end_iso},
                timeout=15,
                allow_redirects=False,
            )
            response.raise_for_status()

            for candle in response.json():
                if start <= candle[0] < batch_end:
                    candles[candle[0]] = candle

            start = batch_end
            time.sleep(0.15)

        ordered = sorted(candles.values(), key=lambda c: c[0])

        if len(ordered) < 120:
            raise RuntimeError("Not enough historical candles")

        timestamps = np.array([c[0] for c in ordered])
        if timestamps[-1] < end - 120 or np.any(np.diff(timestamps) != 60):
            raise RuntimeError("Missing historical candles")

        closes = np.array([self._positive_price(c[4]) for c in ordered])
        self._candle_cache[cache_key] = (time.time(), closes)
        return closes

    def _ewma_vol(self, lam=0.94):
        r2 = self.log_returns ** 2
        weights = lam ** np.arange(len(r2))[::-1]   # oldest -> newest
        weights /= weights.sum()
        return float(np.sqrt(np.sum(weights * r2)))

    def _fit_garch(self):
        """GARCH(1,1)-t forecast of next-minute vol + tail degrees."""
        token = self.tag
        cached = self._garch_cache.get(token)
        if cached and time.time() - cached[0] < self.GARCH_TTL:
            return cached[1], cached[2]

        sigma, df = None, None
        try:
            # arch expects returns in percent; rescale back after
            am = arch_model(
                self.log_returns * 100,
                vol="GARCH", p=1, q=1, dist="t", rescale=False
            )
            res = am.fit(disp="off", show_warning=False)
            if res.convergence_flag != 0:
                raise EstimateUnavailable("GARCH fit did not converge")
            f = res.forecast(horizon=1, reindex=False)
            sigma = float(np.sqrt(f.variance.values[-1, 0])) / 100.0
            df = float(res.params.get("nu", 6.0))
        except Exception:
            pass

        if sigma is None or not np.isfinite(sigma) or sigma <= 0:
            sigma = self._ewma_vol()
            df = None
        if df is None or not (2.1 < df < 200):
            df = 6.0   # conservative fallback; crypto 1m returns usually 3-8

        self._garch_cache[token] = (time.time(), sigma, df)
        return sigma, df

    def refresh_volatility(self):
        self.closes = self.get_candles(lookback_hours=24)
        self.log_returns = np.diff(np.log(self.closes))

        if len(self.log_returns) < 60:
            raise RuntimeError("Not enough returns")

        # Full-sample std as sanity floor; SLOW to crash regime shifts,
        # so only used to validate the GARCH/EWMA output.
        recent_returns = self.log_returns[-60:]
        fallback_std = np.std(recent_returns, ddof=1)
        if not np.isfinite(fallback_std) or fallback_std <= 0:
            raise RuntimeError("Invalid volatility")

        sigma, df = self._fit_garch()
        # Sanity clamp: never trust a forecast more than 4x or less than
        # 0.25x the recent realized std.
        sigma = float(np.clip(sigma, 0.25 * fallback_std, 4.0 * fallback_std))

        if not np.isfinite(sigma) or sigma <= 0:
            raise RuntimeError("Invalid volatility")

        self.vol_1m = sigma
        self.tail_df = df

    def realized_vol_15m(self):
        return self.vol_1m * np.sqrt(15)

    def seconds_to_close(self):
        now = datetime.now(timezone.utc)
        return max((self.close_time - now).total_seconds(), 0)

    def minutes_to_close(self):
        return self.seconds_to_close() / 60

    def _forecast_seconds(self):
        seconds = self.seconds_to_close()
        if seconds <= 0:
            raise EstimateUnavailable("Market has closed")
        if seconds <= self.SETTLEMENT_WINDOW_SECONDS:
            raise EstimateUnavailable("Market is inside the settlement averaging window")
        if self._spot_time is None:
            raise EstimateUnavailable("No fresh spot price")
        self._validate_spot_time(self._spot_time)
        return seconds - self.SETTLEMENT_WINDOW_SECONDS / 2

    # --------------------------------------------------------
    # Probability models
    # --------------------------------------------------------

    def prob_above_lognormal(self):
        minutes = self._forecast_seconds() / 60

        threshold = np.log(self.strike / self.current_price)
        sigma = self.vol_1m * np.sqrt(minutes)
        z = threshold / sigma

        if np.isfinite(self.tail_df) and self.tail_df > 2:
            # Student-t with the SAME std as sigma: rescale so the
            # t-distribution's variance matches, then use its fatter tails.
            scale = np.sqrt((self.tail_df - 2) / self.tail_df)
            return float(stats.t.sf(z / scale, self.tail_df))

        return float(stats.norm.sf(z))

    def prob_above_empirical(self, max_samples=500):
        """Recency-weighted frequency from non-overlapping historical returns."""
        minutes = int(self._forecast_seconds() // 60)
        if minutes < 1:
            return None

        horizon = max(1, min(minutes, 60))
        move_needed = np.log(self.strike / self.current_price)

        # Non-overlapping blocks -> honest sample count,
        # and cap compute for long horizons.
        n_blocks = min(len(self.log_returns) // horizon, max_samples)
        if n_blocks < 30:
            return None

        blocks = self.log_returns[-n_blocks * horizon:].reshape(n_blocks, horizon)
        block_sums = blocks.sum(axis=1)

        # Recency weighting (linear ramp) so the sample reflects the
        # current volatility regime, not last night's.
        w = np.linspace(1.0, 2.0, n_blocks)
        w /= w.sum()

        return float(np.sum(w * (block_sums >= move_needed)) / np.sum(w))

    def prob_above_blend(self, w_model=0.65):
        """Blend the parametric estimate with historical frequencies when available."""
        if not 0 <= w_model <= 1:
            raise ValueError("w_model must be between 0 and 1")
        p_model = self.prob_above_lognormal()
        p_emp = self.prob_above_empirical()

        if p_emp is None:
            return p_model

        return float(w_model * p_model + (1 - w_model) * p_emp)

    def model_market_disagreement(self):
        """Model vs Kalshi mid. A tiny prob edge over a hugely
        disagreeing market usually means the MARKET knows something
        (news, exchange-specific settlement quirks). Treat >15c
        disagreement as a red flag in your loop."""
        if self.yes_bid is None or self.yes_ask is None:
            return None
        if not (0 < self.yes_bid <= self.yes_ask < 1):
            return None
        p_yes = self.prob_above_lognormal()
        return (p_yes - (self.yes_bid + self.yes_ask) / 2) * 100

    def report(self):
        try:
            self.refresh_market()
            self.refresh_volatility()
            self.refresh_spot()
            p_yes = self.prob_above_lognormal()
            p_blend = self.prob_above_blend()
            empirical = self.prob_above_empirical()
            disagreement = self.model_market_disagreement()
        except (requests.RequestException, RuntimeError, ValueError, TypeError,
                KeyError, IndexError) as exc:
            detail = str(exc) if isinstance(exc, EstimateUnavailable) else type(exc).__name__
            print(f"Estimate unavailable: {detail}")
            return

        print("=" * 50)
        print(f"Market:          {self.market_id}")
        print(f"Spot:            ${self.current_price:,.2f}")
        print(f"Strike:          ${self.strike:,.2f}")
        print(f"Seconds left:    {self.seconds_to_close():.1f}")
        print(f"Distance:        ${self.current_price - self.strike:+,.2f}")
        print(f"1m vol (GARCH):  {self.vol_1m:.4%}  (t df: {self.tail_df:.1f})")
        print(f"15m vol:         {self.realized_vol_15m():.4%}")
        print("-" * 50)
        print("Coinbase proxy estimates (settlement uses the CF Benchmarks index)")
        print(f"Model P(YES):    {p_yes*100:.2f}")
        print(f"Blend  P(YES):   {p_blend*100:.2f}")
        if empirical is not None:
            print(f"Emp.   P(YES):   {empirical*100:.2f}")
        if disagreement is not None:
            print(f"Model - market mid: {disagreement:+.2f} cents")
