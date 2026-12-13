import numpy as np
from scipy import stats
from coinbase_api import (CoinbaseAPI)

class WinEstimator:
    def __init__(self, series, parent_app):
        self.series = series

        self.closes = None
        self.log_returns = None
        self.vol_1m = None  

        self.parent_app = parent_app

        self.coinbase_api = self.parent_app.coinbase_api

    def refresh_volatility(self):
        self.closes = self.coinbase_api.get_candles(self.series, lookback_hours=24)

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

    def prob_above_t_mc_v2(
            self,
            strike,
            current_price,
            minutes_to_close,
            n_sims=200_000,
            seed=None
        ):
        
        self.refresh_volatility()

        minutes = float(minutes_to_close)
        strike = float(strike)
        spot = float(current_price)

        if minutes <= 0:
            raise RuntimeError("Market has closed")

        if strike <= 0 or spot <= 0:
            raise ValueError("Invalid price")

        returns = self.log_returns
        returns = returns[np.isfinite(returns)]

        if len(returns) < 60:
            raise RuntimeError("Insufficient returns")

        def ewma_variance(lam):
            weights = lam ** np.arange(len(returns))[::-1]
            return np.average(returns ** 2, weights=weights)

        # Blended volatility
        short_var = ewma_variance(0.94)
        long_var = ewma_variance(0.99)

        volatility = np.sqrt(
            0.65 * short_var +
            0.35 * long_var
        )

        # Fit Student's t
        raw_df, _, _ = stats.t.fit(returns, floc=0)

        if not np.isfinite(raw_df):
            raise RuntimeError("Invalid fitted df")

        df = np.clip(raw_df, 4.0, 30.0)

        # Required logarithmic return
        threshold = np.log(strike / spot)

        # Fractional minute support
        steps = int(np.ceil(minutes))

        durations = np.ones(steps)
        durations[-1] = minutes - (steps - 1)

        # Monte Carlo
        rng = np.random.default_rng(seed)

        z = rng.standard_t(
            df,
            size=(n_sims, steps)
        )

        # Normalize variance
        z *= np.sqrt((df - 2) / df)

        # Scale each time step
        z *= volatility * np.sqrt(durations)

        total_log_ret = z.sum(axis=1)

        probability = float(
            np.mean(total_log_ret >= threshold)
        )

        print(f"Raw df: {raw_df:.4f}")
        print(f"Adjusted df: {df:.4f}")
        print(f"Volatility: {volatility:.8f}")
        print(f"Probability: {probability:.6f}")

        return probability

    def prob_above_jump_diffusion(
        self,
        minutes_to_close,
        strike,
        current_price,
        jump_threshold=3.5
    ):
        self.refresh_volatility()

        minutes = float(minutes_to_close)
        strike = float(strike)
        spot = float(current_price)

        if minutes <= 0:
            return None

        if strike <= 0 or spot <= 0:
            raise ValueError("Invalid price")

        returns = np.asarray(self.log_returns, dtype=float)
        returns = returns[np.isfinite(returns)]

        if len(returns) < 120:
            raise RuntimeError("Insufficient historical returns")

        # Required log return
        threshold = np.log(strike / spot)

        # Robust volatility estimate
        median = np.median(returns)

        mad = np.median(
            np.abs(returns - median)
        )

        robust_sigma = mad * 1.4826

        if robust_sigma <= 0:
            raise RuntimeError("Invalid robust volatility")

        # Identify potential jumps
        jump_mask = (
            np.abs(returns - median)
            > jump_threshold * robust_sigma
        )

        jump_returns = returns[jump_mask]

        # Estimate ordinary volatility using non-jump returns
        lam = 0.94

        weights = lam ** np.arange(len(returns))[::-1]

        normal_returns = returns[~jump_mask]
        normal_weights = weights[~jump_mask]

        if len(normal_returns) < 60:
            raise RuntimeError("Insufficient normal returns")

        sigma = np.sqrt(
            np.average(
                normal_returns ** 2,
                weights=normal_weights
            )
        )

        if not np.isfinite(sigma) or sigma <= 0:
            raise RuntimeError("Invalid diffusion volatility")

        # Zero continuous log drift
        mu = 0.0

        # Estimate jump parameters
        jump_lambda = len(jump_returns) / len(returns)

        if len(jump_returns) >= 5:
            jump_mu = np.mean(jump_returns)
            jump_sigma = np.std(jump_returns, ddof=1)
        else:
            # Too few observations to estimate jumps reliably
            jump_lambda = 0.0
            jump_mu = 0.0
            jump_sigma = 0.0

            # Restore total volatility when jumps are disabled
            sigma = self.vol_1m

        # Expected number of jumps
        expected_jumps = jump_lambda * minutes

        # Include enough terms to capture virtually all
        # of the Poisson probability mass
        max_jumps = int(
            stats.poisson.ppf(
                1 - 1e-12,
                expected_jumps
            )
        )

        k = np.arange(max_jumps + 1)

        # Probability of exactly k jumps
        jump_probs = stats.poisson.pmf(
            k,
            expected_jumps
        )

        # Conditional return distribution
        means = mu * minutes + k * jump_mu

        variances = (
            sigma ** 2 * minutes
            + k * jump_sigma ** 2
        )

        # Probability of exceeding strike given k jumps
        conditional_probs = stats.norm.sf(
            (threshold - means) / np.sqrt(variances)
        )

        probability = np.sum(
            jump_probs * conditional_probs
        )

        return float(np.clip(probability, 0.0, 1.0))