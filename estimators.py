import numpy as np
from scipy import stats
from coinbase_api import (CoinbaseAPI)

class WinEstimator:
    def __init__(self, series):
        self.series = series

        self.closes = None
        self.log_returns = None
        self.vol_1m = None

        self.coinbase_api = CoinbaseAPI()

    #def run_volatility(self):
    #def run_

    #statistical price path
    #volatility
    #historical 
    #simulation

    def refresh_volatility(self):
        self.closes = self.coinbase_api.get_candles(self.series, lookback_hours=24)
        #candles

        self.log_returns = np.diff(
            np.log(self.closes)
        )

        lam = 0.94
        weights = lam ** np.arange(len(self.log_returns))[::-1]
        self.vol_1m = np.sqrt(np.sum(weights * self.log_returns**2) / np.sum(weights))

        if not np.isfinite(self.vol_1m) or self.vol_1m <= 0:
            raise RuntimeError("Invalid volatility")

    def prob_above_t_mc(self, strike, current_price, minutes_to_close, n_sims=200_000):
        self.refresh_volatility()
        minutes = float(minutes_to_close)
        stwike = float(strike)
        cuwwent_pwice = float(current_price)

        #minutes, spot, strike
        #log returns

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