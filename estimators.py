import numpy as np
from arch import arch_model
from datetime import datetime, timezone
import re
from websockets.sync.client import connect
import json
import time
import requests
from scipy import stats

from market_data import (
    MarketData
)

from config import (
    SIDE_UP,
    COINBASE_URL
)

class MonteCarloEstimator:
    def __init__(self, simulations=20000):
        self.simulations = simulations
        self.market_database = MarketData()
        self.rng = np.random.default_rng()

    def estimate(self, market, side="up"):
        if side not in ("up", "down"):
            raise ValueError("Invalid side.")
        stats = self.market_database.crypto_statistics(market)
        spot = stats["spot"]
        strike = stats["strike"]
        direction = stats["direction"]
        minutes_left = stats["minutes_left"]
        returns = np.array(stats["returns"], dtype=float)
        full_minutes = int(minutes_left)

        fraction = minutes_left - full_minutes

        cumulative_returns = np.zeros(self.simulations)

        for _ in range(full_minutes):

            sampled_returns = self.rng.choice(
                returns,
                size=self.simulations,
                replace=True
            )

            cumulative_returns += sampled_returns

        # Account for remaining seconds
        if fraction > 0:

            sampled_returns = self.rng.choice(
                returns,
                size=self.simulations,
                replace=True
            )

            cumulative_returns += (
                sampled_returns * np.sqrt(fraction)
            )

        final_prices = spot * np.exp(cumulative_returns)

        if direction == "above":
            p_yes = np.mean(final_prices > strike)

        elif direction == "below":
            p_yes = np.mean(final_prices < strike)

        else:
            raise ValueError("Invalid market direction.")

        if side == "up":
            return float(p_yes)

        return float(1 - p_yes)

class ChanceEstimator:
    def estimate(self, market, side):
        market_database = MarketData()
        stats = market_database.crypto_statistics(market)
        p = stats['p_yes'] if side == SIDE_UP else 1 - stats['p_yes']
        return p

class GARCHEstimator:

    def __init__(self, simulations=30000):
        self.simulations = simulations
        self.market_database = MarketData()
        self.rng = np.random.default_rng()

    def estimate(self, market, side="up"):

        if side not in ("up", "down"):
            raise ValueError("Invalid side.")

        stats = self.market_database.crypto_statistics(market)

        spot = float(stats["spot"])
        strike = float(stats["strike"])
        direction = stats["direction"]
        minutes_left = float(stats["minutes_left"])

        returns = np.array(stats["returns"], dtype=float)

        returns = returns * 100

        if len(returns) < 200:
            raise ValueError("Insufficient historical returns for GARCH.")

        model = arch_model(
            returns,
            mean="Zero",
            vol="GARCH",
            p=1,
            q=1,
            dist="StudentsT",
            rescale=False
        )

        fitted = model.fit(disp="off")

        if fitted.convergence_flag != 0:
            raise ValueError("GARCH model failed to converge.")

        params = fitted.params

        omega = float(params["omega"])
        alpha = float(params["alpha[1]"])
        beta = float(params["beta[1]"])
        nu = float(params["nu"])

        if nu <= 2:
            raise ValueError("Invalid Student-t degrees of freedom.")

        forecast = fitted.forecast(horizon=1)
        initial_variance = float(
            forecast.variance.iloc[-1, 0]
        )

        if not np.isfinite(initial_variance) or initial_variance <= 0:
            raise ValueError("Invalid forecast variance.")

        variance = np.full(
            self.simulations,
            initial_variance
        )

        log_prices = np.full(
            self.simulations,
            np.log(spot)
        )

        full_minutes = int(minutes_left)
        fraction = minutes_left - full_minutes

        scale = np.sqrt((nu - 2) / nu)

        for _ in range(full_minutes):

            shocks = self.rng.standard_t(
                nu,
                size=self.simulations
            ) * scale

            simulated_returns = (
                np.sqrt(variance) * shocks
            )

            log_prices += simulated_returns / 100

            variance = (
                omega
                + alpha * simulated_returns ** 2
                + beta * variance
            )

            variance = np.maximum(variance, 1e-12)

        if fraction > 0:

            shocks = self.rng.standard_t(
                nu,
                size=self.simulations
            ) * scale

            simulated_returns = (
                np.sqrt(variance * fraction) * shocks
            )

            log_prices += simulated_returns / 100

        final_prices = np.exp(log_prices)

        if not np.all(np.isfinite(final_prices)):
            raise ValueError("Invalid simulated prices.")

        if direction == "above":
            wins = np.sum(final_prices > strike)

        elif direction == "below":
            wins = np.sum(final_prices < strike)

        else:
            raise ValueError("Invalid market direction.")

        p_yes = (wins + 0.5) / (self.simulations + 1)

        return float(
            p_yes if side == "up" else 1 - p_yes
        )

class UpDown:
    def __init__(self, kalshi_api, series):
        self.kalshi = kalshi_api
        self.session = requests.Session()
        self.series = series

        self.strike = None
        self.current_price = None
        self.market_id = None
        self.close_time = None
        self.yes_bid = None
        self.yes_ask = None

        self.closes = None
        self.log_returns = None
        self.vol_1m = None

        if self.series == "KXBTC15M":
            self.tag = "BTC"
        elif self.series == "KXETH15M":
            self.tag = "ETH"
        elif self.series == "KXSOL15M":
            self.tag = "SOL"
        elif self.series == "KXXRP15M":
            self.tag = "XRP"

        self.refresh_market()
        self.refresh_spot()
        self.refresh_volatility()

    def refresh_market(self):
        #
        markets = self.kalshi.markets(self.series)["markets"]
        now = datetime.now(timezone.utc)

        active = []

        for m in markets:
            if m.get("status") != "active":
                continue

            opens = datetime.fromisoformat(
                m["open_time"].replace("Z", "+00:00")
            )

            closes = datetime.fromisoformat(
                m["close_time"].replace("Z", "+00:00")
            )

            if opens <= now < closes:
                active.append(m)

        if not active:
            raise RuntimeError("No active market found")

        m = min(active, key=lambda x: x["close_time"])
        #
        #strike = self.market_data.get("floor_strike")
        strike = m.get("floor_strike")

        if strike is None:
            subtitle = m.get("yes_sub_title", "")

            match = re.search(
                r"Target price:\s*\$?([\d,]+(?:\.\d+)?)",
                subtitle
            )

            if match:
                strike = float(
                    match.group(1).replace(",", "")
                )

        if strike is None:
            raise RuntimeError("Strike not published yet")

        self.strike = float(strike)
        self.market_id = m["ticker"]

        self.close_time = datetime.fromisoformat(
            m["close_time"].replace("Z", "+00:00")
        )

        bid = m.get("yes_bid_dollars")
        ask = m.get("yes_ask_dollars")

        self.yes_bid = float(bid) if bid is not None else None
        self.yes_ask = float(ask) if ask is not None else None

    def get_current_price(self):
        url = "wss://ws-feed.exchange.coinbase.com"

        with connect(url, open_timeout=5) as ws:

            ws.send(json.dumps({
                "type": "subscribe",
                "product_ids": [f"{self.tag}-USD"],
                "channels": ["ticker"]
            }))

            deadline = time.monotonic() + 10

            while time.monotonic() < deadline:
                data = json.loads(ws.recv(timeout=5))

                if data.get("type") == "ticker":
                    return float(data["price"])

            raise TimeoutError("No ticker received")

    def refresh_spot(self):
        self.current_price = self.get_current_price()

    def get_candles(self, lookback_hours=24):

        end = int(time.time()) // 60 * 60
        start = end - lookback_hours * 3600

        candles = {}

        while start < end:

            # Coinbase allows up to 300 candles per request
            batch_end = min(start + 299 * 60, end)

            start_iso = datetime.fromtimestamp(
                start, timezone.utc
            ).isoformat()

            end_iso = datetime.fromtimestamp(
                batch_end, timezone.utc
            ).isoformat()

            response = self.session.get(
                COINBASE_URL + f"/products/{self.tag}-USD/candles",
                params={
                    "granularity": 60,
                    "start": start_iso,
                    "end": end_iso
                },
                timeout=15
            )

            response.raise_for_status()

            for candle in response.json():
                timestamp = candle[0]

                # Exclude unfinished candles
                if start <= timestamp < batch_end:
                    candles[timestamp] = candle

            start = batch_end
            time.sleep(0.15)

        ordered = sorted(candles.values(), key=lambda c: c[0])

        if len(ordered) < 30:
            raise RuntimeError("Not enough historical candles")

        timestamps = np.array([c[0] for c in ordered])

        if np.any(np.diff(timestamps) != 60):
            raise RuntimeError("Missing historical candles")

        return np.array(
            [c[4] for c in ordered],
            dtype=float
        )

    def refresh_volatility(self):

        self.closes = self.get_candles(lookback_hours=24)

        self.log_returns = np.diff(
            np.log(self.closes)
        )

        recent_returns = self.log_returns[-60:]

        self.vol_1m = np.std(
            recent_returns,
            ddof=1
        )

        if not np.isfinite(self.vol_1m) or self.vol_1m <= 0:
            raise RuntimeError("Invalid volatility")

    def realized_vol_15m(self):
        return self.vol_1m * np.sqrt(15)

    def seconds_to_close(self):

        now = datetime.now(timezone.utc)

        return max(
            (self.close_time - now).total_seconds(),
            0
        )

    def minutes_to_close(self):
        return self.seconds_to_close() / 60

    # --------------------------------------------------------
    # Normal distribution of log returns
    # Terminal spot approximation
    # --------------------------------------------------------

    def prob_above_lognormal(self):

        minutes = self.minutes_to_close()

        if minutes <= 0:
            raise RuntimeError("Market has closed")

        threshold = np.log(
            self.strike / self.current_price
        )

        sigma = self.vol_1m * np.sqrt(minutes)

        return float(
            stats.norm.sf(
                threshold,
                loc=0,
                scale=sigma
            )
        )

    # --------------------------------------------------------
    # Empirical probability using historical returns
    # --------------------------------------------------------

    def prob_above_empirical(self):

        minutes = self.minutes_to_close()

        if minutes < 1:
            return None

        horizon = max(1, round(minutes))

        move_needed = np.log(
            self.strike / self.current_price
        )

        rolling_returns = np.convolve(
            self.log_returns,
            np.ones(horizon),
            mode="valid"
        )

        return float(
            np.mean(rolling_returns >= move_needed)
        )

    def report_p_up(self):
        p_yes = self.prob_above_lognormal()

        return p_yes

    def report_empirical_up(self):
        empirical = self.prob_above_empirical()
        return empirical

    def report(self):

        p_yes = self.prob_above_lognormal()
        p_no = 1 - p_yes

        empirical = self.prob_above_empirical()

        #print("=" * 50)
        #print(f"Market:        {self.market_id}")
        #print(f"Spot:          ${self.current_price:,.2f}")
        #print(f"Strike:        ${self.strike:,.2f}")
        #print(f"Seconds left:  {self.seconds_to_close():.1f}")

        #print(
        #    f"Distance:      "
        #    f"${self.current_price - self.strike:+,.2f}"
        #)

        #print(f"1m volatility: {self.vol_1m:.4%}")
        #print(f"15m volatility:{self.realized_vol_15m():.4%}")

        #print("-" * 50)

        #print(f"Model P(YES):  {(p_yes*100):.2f}")
        #print(f"Model P(NO):   {(p_no*100):.2f}")

        return p_yes

        #

        if empirical is not None:
            print(f"Empirical YES: {(empirical*100):.2f}")
            print(f"Empirical NO: {((1 - empirical)*100):.2f}")

        #return empirical

        #print(f"YES fair value: {p_yes * 100:.2f} cents")
        #print(f"NO fair value:  {p_no * 100:.2f} cents")

        if (
            self.yes_bid is not None
            and self.yes_ask is not None
            and 0 < self.yes_bid <= self.yes_ask < 1
        ):

            mid = (self.yes_bid + self.yes_ask) / 2

            #print(f"Kalshi midpoint: {mid:.2%}")
            #print(f"Kalshi YES ask:  {self.yes_ask:.2%}")

            edge = p_yes - self.yes_ask

            #print(f"Gross YES edge:  {edge * 100:+.2f} cents")

        #if self.seconds_to_close() <= 60:
            #print("WARNING: Final settlement averaging window")