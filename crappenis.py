import json
import threading
import time

import numpy as np
from scipy import stats
from coinbase_api import (CoinbaseAPI)

class CrapVagina:
    def __init__(self, series, parent_app):
        self.series = series

        self.closes = None
        self.log_returns = None
        self.vol_1m = None
        self.parent_app = parent_app
        self.coinbase_api = self.parent_app.coinbase_api
        self._volatility_lock = threading.Lock()
        self._refreshed_at = float("-inf")

    def refresh_volatility(self):
        with self._volatility_lock:
            if time.monotonic() - self._refreshed_at < 60:
                return

            closes = np.asarray(
                self.coinbase_api.get_candles(self.series, lookback_hours=24),
                dtype=float,
            )
            if closes.ndim != 1 or closes.size < 2:
                raise RuntimeError("Not enough historical candles")
            if not np.all(np.isfinite(closes) & (closes > 0)):
                raise RuntimeError("Invalid candle prices")

            returns = np.diff(np.log(closes))
            weights = 0.94 ** np.arange(returns.size - 1, -1, -1)
            volatility = np.sqrt(np.average(returns**2, weights=weights))
            if not np.isfinite(volatility) or volatility <= 0:
                raise RuntimeError("Invalid volatility")

            self.closes = closes
            self.log_returns = returns
            self.vol_1m = volatility
            self._refreshed_at = time.monotonic()

    def prob_above_settlement(self, strike, close_time, benchmark, *, now=None):
        """Estimate P(final benchmark average >= strike) for a 15-minute market.

        close_time and optional now are Unix seconds. Pass the Kalshi
        cfbenchmarks_value message's msg object as benchmark. Supplying now
        controls feed-age validation for replay, but replay also requires
        providing candle data as it existed at that time.
        """
        strike = float(strike)
        close_ms = int(round(float(close_time) * 1000))
        now_ms = 1000 * (time.time() if now is None else float(now))
        if not np.isfinite(strike) or strike <= 0:
            raise ValueError("Invalid strike")
        if not np.isfinite(now_ms) or close_ms % 900_000:
            raise ValueError("Expected a quarter-hour close and valid clock time")

        try:
            frame = json.loads(benchmark["data"])
            tick_ms = int(frame["time"])
            price = float(frame["value"])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError("CF Benchmarks tick unavailable") from exc

        expected_index = {
            "KXBTC15M": "BRTI",
            "KXETH15M": "ETHUSD_RTI",
            "KXSOL15M": "SOLUSD_RTI",
            "KXXRP15M": "XRPUSD_RTI",
        }.get(self.series)
        if expected_index is None or frame.get("id") != expected_index:
            raise ValueError("CF Benchmarks index does not match the market")
        if not np.isfinite(price) or price <= 0:
            raise ValueError("Invalid CF Benchmarks price")
        if not 0 <= now_ms - tick_ms <= 5000:
            raise ValueError("CF Benchmarks tick is stale or ahead of the clock")
        if now_ms >= close_ms:
            raise ValueError("Market has closed")

        # Kalshi's quarter-hour field accumulates readings from start + 1s
        # through the close tick. The rolling 60s field is a different window.
        start_ms = close_ms - 60_000
        observed = 0
        observed_sum = 0.0
        if tick_ms > start_ms:
            try:
                partial = benchmark["last_60s_windowed_average_15min"]
                window_start = int(partial["window_start_ts_ms"])
                window_end = int(partial["window_end_ts_exclusive"])
                observed = int(partial["window_size"])
                average = float(partial["value"])
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                raise ValueError("Final-minute benchmark average unavailable") from exc

            expected_count = (tick_ms - start_ms) // 1000
            if (
                window_start != start_ms
                or window_end != tick_ms
                or not 1 <= observed < 60
                or observed != expected_count
                or not np.isfinite(average)
                or average <= 0
            ):
                raise ValueError("Final-minute benchmark average is incomplete or mismatched")
            observed_sum = observed * average

        self.refresh_volatility()
        if now is None:
            check_ms = time.time() * 1000
            if check_ms >= close_ms or check_ms - tick_ms > 5000:
                raise ValueError("Benchmark snapshot expired while loading volatility")

        # In a zero-drift local price model, every price innovation affects
        # all subsequent readings. Sum those squared weights to account for
        # correlation across the remaining samples.
        remaining = 60 - observed
        first_unknown_ms = start_ms + (observed + 1) * 1000
        first_delay = (first_unknown_ms - tick_ms) / 1000
        subsequent_weights = np.arange(1, remaining, dtype=float) / 60
        variance_time = first_delay * (remaining / 60)**2 + np.sum(
            subsequent_weights**2
        )
        mean = (observed_sum + remaining * price) / 60
        sigma = price * self.vol_1m * np.sqrt(variance_time / 60)
        return float(stats.norm.sf((strike - mean) / sigma))

    def prob_above_t_mc(self, strike, current_price, minutes_to_close, n_sims=200_000):
        self.refresh_volatility()
        minutes = float(minutes_to_close)
        stwike = float(strike)
        cuwwent_pwice = float(current_price)

        if minutes <= 0:
            raise RuntimeError("Market has closed")

        steps = int(np.ceil(minutes))

        threshold = np.log(stwike / cuwwent_pwice)

        df, _, _ = stats.t.fit(self.log_returns)

        if df <= 2:
            df = 2.5

        rng = np.random.default_rng()
        z = rng.standard_t(df, size=(n_sims, steps)) / np.sqrt(df / (df - 2))

        total_log_ret = (self.vol_1m * z).sum(axis=1)

        return float(np.mean(total_log_ret >= threshold))

    def prob_above_lognormal(self, minutes_to_close, strike, current_price):
        self.refresh_volatility()
        minutes = float(minutes_to_close)
        stwike = float(strike)
        cuwwent_pwice = float(current_price)

        if minutes <= 0:
            raise RuntimeError("Market has closed")

        threshold = np.log(
            stwike / cuwwent_pwice
        )

        sigma = self.vol_1m * np.sqrt(minutes)

        self.mu_1m = np.mean(self.log_returns)
        mu = self.mu_1m * minutes
        
        sigma = self.vol_1m * np.sqrt(minutes)

        drift = float(
            stats.norm.sf(
                (threshold - mu) / sigma
            )
        )

        return drift

    def prob_above_empirical(self, minutes_to_close, strike, current_price):
        self.refresh_volatility()
        minutes = float(minutes_to_close)
        stwike = float(strike)
        cuwwent_pwice = float(current_price)

        if minutes <= 0:
            return None

        horizon = max(1, round(minutes))

        move_needed = np.log(
            stwike / cuwwent_pwice
        )

        rolling_returns = np.convolve(
            self.log_returns,
            np.ones(horizon),
            mode="valid"
        )

        return float(
            np.mean(rolling_returns >= move_needed)
        )