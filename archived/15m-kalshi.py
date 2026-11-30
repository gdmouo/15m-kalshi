from decimal import Decimal, InvalidOperation, ROUND_UP
from uuid import uuid4
import base64
import datetime as dt
import math
import re
import statistics
import threading
from datetime import datetime, timezone
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from urllib.parse import urlparse
import json
from pathlib import Path
from urllib.parse import urlparse, urlencode
from arch import arch_model
from collections import deque
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import numpy as np
import sys

import json
import time
import math
import re
import numpy as np
import requests

from datetime import datetime, timezone
from scipy import stats
from websockets.sync.client import connect

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DEMO_URL = 'https://external-api.demo.kalshi.co/trade-api/v2'
PRODUCTION_URL = 'https://external-api.kalshi.com/trade-api/v2'
COINBASE_URL = 'https://api.exchange.coinbase.com'

KELLY_FRACTION = 0.25
DEFAULT_FEE_CENTS = '0'

if getattr(sys, "frozen", False):
    project_dir = Path(sys.executable).resolve().parent.parent
else:
    project_dir = Path(__file__).resolve().parent

files_dir = project_dir

project_root = Path(__file__).resolve().parent

SETTINGS_FILE = project_dir / "files/.kellykalshi_settings.json"

MACHINE_A_SETTINGS_FILE = project_dir / "files/.machine_a_settings.json"
MACHINE_A_ORDER_HISTORY_FILE = project_dir / "files/.machine_a_order_history.json"

MACHINE_B_SETTINGS_FILE = project_dir / "files/.machine_b_settings.json"
MACHINE_B_ORDER_HISTORY_FILE = project_dir / "files/.machine_b_order_history.json"

MACHINE_C_SETTINGS_FILE = project_dir / "files/.machine_c_settings.json"
MACHINE_C_ORDER_HISTORY_FILE = project_dir / "files/.machine_c_order_history.json"

MACHINE_D_SETTINGS_FILE = project_dir / "files/.machine_d_settings.json"
MACHINE_D_ORDER_HISTORY_FILE = project_dir / "files/.machine_d_order_history.json"

KELLY_QUARTER_FRACTION = 0.25

FILL_OR_KILL = "fill_or_kill"
GOOD_TILL_CANCELED = "good_till_canceled"
IMMEDIATE_OR_CANCEL = "immediate_or_cancel"

SUPPORTED_CRYPTO = {
    'BTC': {'name': 'Bitcoin', 'product': 'BTC-USD'},
    'ETH': {'name': 'Ethereum', 'product': 'ETH-USD'},
    'SOL': {'name': 'Solana', 'product': 'SOL-USD'},
    'XRP': {'name': 'XRP', 'product': 'XRP-USD'},
}

INTEND_BUY = "buy"
INTEND_SELL = "sell"
SIDE_UP = "up"
SIDE_DOWN = "down"

def utc_datetime(value):
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(str(value).replace('Z', '+00:00')).astimezone(dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def market_price_cents(market, side):
    """Only executable ask quotes: never substitute last trade for an ask."""
    
    if side == SIDE_UP:
        side_get = 'yes'
    else:
        side_get = 'no'

    value = market.get(f'{side_get}_ask_dollars')
    if value not in (None, ''):
        return float(value) * 100
    value = market.get(f'{side_get}_ask')
    if value not in (None, ''):
        return float(value)
    return None

class API:
    def __init__(self, key_id, private_key_path, environment):
        if not key_id or not private_key_path:
            raise ValueError('Enter your Kalshi API Key ID and PEM path.')
        self.key_id = key_id
        with open(private_key_path, 'rb') as file:
            self.private_key = serialization.load_pem_private_key(file.read(), password=None)
        self.base_url = DEMO_URL if environment == 'Demo' else PRODUCTION_URL

    def create_signature(self, timestamp, method, path):
        message = f"{timestamp}{method}{path.split('?')[0]}".encode()
        if isinstance(self.private_key, Ed25519PrivateKey):
            signature = self.private_key.sign(message)
        else:
            signature = self.private_key.sign(message, padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.DIGEST_LENGTH), hashes.SHA256())
        return base64.b64encode(signature).decode()

    def get(self, path):
        return self.request("GET", path)

    def request(self, method, path, data=None):
        timestamp = str(int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000))
        sign_path = urlparse(self.base_url + path).path
        headers = {
            'KALSHI-ACCESS-KEY': self.key_id,
            'KALSHI-ACCESS-SIGNATURE': self.create_signature(timestamp, method, sign_path),
            'KALSHI-ACCESS-TIMESTAMP': timestamp
        }
        response = requests.request(
            method, self.base_url + path, headers=headers, json=data, timeout=15
        )
        if not response.ok:
            raise ValueError(f"Kalshi returned HTTP {response.status_code}: {response.text}")
        return response.json()

    def make_order(self, ticker, side, count, price, order_id, time_in_force, reduce_op):
        up_price = price if side == SIDE_UP else Decimal("1") - price
        return self.request("POST", "/portfolio/events/orders", {
            "ticker": ticker,
            "side": "bid" if side == SIDE_UP else "ask",
            "count": f"{count:.2f}",
            "price": f"{up_price:.4f}",
            "time_in_force": time_in_force,
            "reduce_only": reduce_op,
            "self_trade_prevention_type": "taker_at_cross",
            "client_order_id": order_id,
        })

    def transfer_between_indexes(self, source, destination, dollars, transfer_id):
        return self.request("POST", "/portfolio/intra_exchange_instance_transfer", {
            "amount": int(dollars * 10000),
            "source": "event_contract",
            "destination": "event_contract",
            "source_exchange_shard": source,
            "destination_exchange_shard": destination,
            "source_subaccount": 0,
            "destination_subaccount": 0,
            "client_transfer_id": transfer_id,
        })

    def markets(self, ticker):
        markets = []
        cursor = None
        for _ in range(10):
            params = {'series_ticker': ticker.upper(), 'status': 'open', 'limit': 200}
            if cursor:
                params['cursor'] = cursor
            response = requests.get(self.base_url + '/markets', params=params, timeout=15)
            response.raise_for_status()
            data = response.json()
            markets.extend(data.get('markets', []))
            cursor = data.get('cursor')
            if not cursor:
                break
        return {'markets': markets}

    def market(self, ticker):
        response = requests.get(self.base_url + '/markets/' + ticker, timeout=15)
        response.raise_for_status()
        return response.json()['market']

    def get_pages(self, path, collection, params=None):
        params = dict(params or {})
        result = []
        cursor = None
        for _ in range(100):
            query = dict(params)
            query['limit'] = 200
            if cursor:
                query['cursor'] = cursor
            data = self.get(path + '?' + urlencode(query))
            result.extend(data.get(collection, []))
            cursor = data.get('cursor')
            if not cursor:
                return result
        raise RuntimeError('Pagination limit exceeded; cannot safely verify exchange history.')

    def executable_bid(self, ticker, side):
        data = self.get('/markets/' + ticker + '/orderbook')
        book = data.get('orderbook_fp', {})
        rows = book.get('yes_dollars' if side == SIDE_UP else 'no_dollars', [])
        if not rows:
            return None, Decimal('0')
        price = max(Decimal(str(row[0])) for row in rows)
        qty = sum((Decimal(str(row[1])) for row in rows if Decimal(str(row[0])) == price), Decimal('0'))
        return price, qty

class MarketData:
    def identify_crypto(self, market):
        ticker = str(market.get('ticker') or '').upper()
        series = str(market.get('series_ticker') or '').upper()
        identifiers = (ticker, series)
        from_ids = {symbol for symbol in SUPPORTED_CRYPTO
                    if any(value.startswith('KX' + symbol) for value in identifiers)}
        if len(from_ids) > 1:
            raise ValueError('Conflicting cryptocurrency identifiers; no estimate generated.')
        if len(from_ids) == 1:
            return next(iter(from_ids))

        title = str(market.get('title') or '')
        patterns = {
            'BTC': r'\b(?:BTC|Bitcoin)\b',
            'ETH': r'\b(?:ETH|Ethereum|Ether)\b',
            'SOL': r'\b(?:SOL|Solana)\b',
            'XRP': r'\b(?:XRP|Ripple)\b',
        }
        found = {symbol for symbol, pattern in patterns.items()
                if re.search(pattern, title, re.IGNORECASE)}
        if len(found) != 1:
            raise ValueError('Only unambiguous BTC, ETH and SOL price markets are supported; no estimate generated.')
        return next(iter(found))


    def extract_crypto_threshold(self, market):
        title = ' '.join(str(market.get(k) or '') for k in
                        ('title', 'subtitle', 'yes_sub_title', 'rules_primary')).lower()
        above = bool(re.search(r'\b(?:above|over|greater than|at least|or higher|or more)\b', title))
        below = bool(re.search(r'\b(?:below|under|less than|at most|or lower)\b', title))
        if above == below:
            raise ValueError('Cannot identify an unambiguous ABOVE/BELOW threshold. Dynamic UP/DOWN contracts need the official reference price and settlement feed.')
        direction = 'above' if above else 'below'
        strike = market.get('floor_strike') if above else market.get('cap_strike')
        if strike in (None, ''):
            raise ValueError('No explicit numeric floor_strike/cap_strike; no estimate generated.')
        strike = float(strike)
        if not math.isfinite(strike) or strike <= 0:
            raise ValueError('Invalid cryptocurrency USD threshold; no estimate generated.')
        return direction, strike

    def crypto_statistics(self, market):
        symbol = self.identify_crypto(market)
        product = SUPPORTED_CRYPTO[symbol]['product']
        direction, strike = self.extract_crypto_threshold(market)
        close = utc_datetime(market.get('close_time'))
        now = dt.datetime.now(dt.timezone.utc)
        if close is None or close <= now:
            raise ValueError('Market close time is missing or already passed.')
        minutes_left = (close - now).total_seconds() / 60
        if minutes_left > 24 * 60:
            raise ValueError('This short-horizon crypto model only supports markets closing within 24 hours.')

        ticker_response = requests.get(f'{COINBASE_URL}/products/{product}/ticker', timeout=15)
        ticker_response.raise_for_status()
        spot = float(ticker_response.json()['price'])
        if not math.isfinite(spot) or spot <= 0:
            raise ValueError('Invalid Coinbase spot price.')
        candles_response = requests.get(f'{COINBASE_URL}/products/{product}/candles',
                                        params={'granularity': 60}, timeout=15)
        candles_response.raise_for_status()
        candles = sorted(candles_response.json(), key=lambda row: row[0])
        candles = [c for c in candles if len(c) >= 5 and float(c[4]) > 0]
        current_minute = int(now.timestamp() // 60) * 60
        closes = [(int(c[0]), float(c[4])) for c in candles if int(c[0]) < current_minute]
        returns = [math.log(b[1] / a[1]) for a, b in zip(closes, closes[1:])
                if b[0] - a[0] == 60]
        if len(returns) < 60:
            raise ValueError(f'Not enough consecutive historical {symbol} minute candles to estimate volatility.')
        sigma_minute = statistics.stdev(returns)
        if not math.isfinite(sigma_minute) or sigma_minute <= 0:
            raise ValueError('Invalid measured volatility; cannot estimate probability.')
        z = math.log(strike / spot) / (sigma_minute * math.sqrt(minutes_left))
        cdf = 0.5 * (1 + math.erf(z / math.sqrt(2)))
        p_yes = 1 - cdf if direction == 'above' else cdf
        return {
            'symbol': symbol,
            'p_yes': min(1, max(0, p_yes)),
            'spot': spot,
            'strike': strike,
            'direction': direction,
            'minutes_left': minutes_left,
            'sigma_minute': sigma_minute,
            'sample_count': len(returns),
            'returns': returns,
            'source': f'Coinbase Exchange {product} ticker and 1-minute candles',
            'warning': (
                'Exploratory zero-drift lognormal model only. '
                'Coinbase prices may NOT match Kalshi settlement index.'
            )
        }

class KellyCalculator:
    def calculate(self, estimate, price_cents, fee_cents, balance, multiplier):
        e = float(estimate)
        f = float(fee_cents)

        if not 0 <= e <= 1:
            raise ValueError('Win probability percentage must be between 0 and 100%.')
        if price_cents is None or not 0 < price_cents < 100:
            raise ValueError('No executable ask quote is available.')
        if f < 0 or not math.isfinite(f):
            raise ValueError('Fee must be a nonnegative finite number.')
        if balance < 0:
            raise ValueError('Bankroll cannot be negative.')

        effective_cost = (price_cents + f) / 100
        if effective_cost >= 1:
            print('zz')
            raise ValueError('Cost including estimated fees must be below $1.')
        full_kelly = max(0, (e - effective_cost) / (1 - effective_cost))
        wager = balance * full_kelly * multiplier
        return wager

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

class MetricCalculator:
    def __init__(self):
        self.percent_changes = deque(maxlen = 60)

    def get_std(self):
        if (len(self.percent_changes) < 2):
            return None
        return np.std(self.percent_changes,ddof=1)

    def add_data(self,percent_change):
        self.percent_changes.append(float(percent_change))

    def reset_data(self):
        self.percent_changes = deque(maxlen = 60)

class LoopMachine:
    def __init__(self, root, panel, parent_app, settings_file_path, order_history_path):
        self.loop_thread = threading.Event()
        self.loop_index = 0
        self.loop_running = False
        self.last_order_ticker = ""
        self.last_order_side = ""
        self.last_order_count = 0
        self.last_order_price = 0
        self.panel = panel
        self.root = root
        self.last_order_percent_change = None
        self.parent_app = parent_app
        self.settings_file = settings_file_path
        self.order_file = order_history_path

        self.build_ui()

        self.load_settings()

    def build_ui(self):
        self.build_settings_ui()
        self.build_last_order_view_ui()
        self.build_machine_text_box_ui()

    def run_worker(self, job, success, error=None):
        def worker():
            try:
                result = job()
            except Exception as exc:
                self.root.after(0, lambda e=str(exc): (error(e)))
            else:
                self.root.after(0, lambda result=result: success(result))
        threading.Thread(target=worker, daemon=True).start()

    def build_ui(self):
        self.build_settings_ui()
        self.build_last_order_view_ui()
        self.build_machine_text_box_ui()

    def build_settings_ui(self):
        frame = ttk.LabelFrame(self.panel, text='Execution settings', padding=10)
        frame.pack(fill='x', pady=5)
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.execute_loop_button = ttk.Button(row, text='Execute', command=self.toggle_execution_loop)
        self.execute_loop_button.pack(side='left')
        ttk.Label(row, text='Run every: ').pack(side='left', padx=12)
        self.sec_entry = ttk.Entry(
                row,
                width=10,
            )
        self.sec_entry.pack(side='left', fill='x', expand=False)
        self.sec_entry.insert(0, '5')
        ttk.Label(row, text='seconds').pack(side='left', padx=12)
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Balance minimum').pack(side='left')
        self.bal_min_entry = ttk.Entry(row, width=7)
        self.bal_min_entry.pack(side='left', padx=5)
        ttk.Label(row, text='Balance maximum').pack(side='left')
        self.bal_max_entry = ttk.Entry(row, width=7)
        self.bal_max_entry.pack(side='left', padx=5)

        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.monitor_side = tk.StringVar(value='buy')
        self.button_one = ttk.Radiobutton(row, text='BUY', variable=self.monitor_side, value=INTEND_BUY,
                        command=None)
        self.button_one.pack(side='left', padx=5)
        self.button_two = ttk.Radiobutton(row, text='SELL', variable=self.monitor_side, value=INTEND_SELL,
                        command=None)
        self.button_two.pack(side='left', padx=5)

        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Estimation method: ', width = 17).pack(side='left')
        
        self.estimation_method = tk.StringVar(value="Standard Logistical")

        self.estimation_method_combo = ttk.Combobox(
        row,
        textvariable=self.estimation_method,
        values=[
            "Standard Logistical", "Monte Carlo", "Garche", "Empirical"
        ],
        state="readonly",
        width=18
        )
        self.estimation_method_combo.pack(side="left")
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text="Kelly Fraction:", width=14).pack(side="left")
        self.kelly_fraction = tk.StringVar(value="Quarter (25%)")
        self.kelly_fraction_combo = ttk.Combobox(
        row,
        textvariable=self.kelly_fraction,
        values=[
            "Full (100%)",
            "Half (50%)",
            "Quarter (25%)",
        ],
        state="readonly",
        width=18
        )
        self.kelly_fraction_combo.pack(side="left")
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Series ticker:', width = 14).pack(side='left')
        self.series_ticker_entry = tk.StringVar(value="KXBTC15M")

        self.series_ticker_entry_combo = ttk.Combobox(
        row,
        textvariable=self.series_ticker_entry,
        values=[
            "KXBTC15M",
            "KXETH15M",
            "KXSOL15M",
            "KXXRP15M"
        ],
        state="readonly",
        width=18
        )
        self.series_ticker_entry_combo.pack(side="left")

        row = ttk.Frame(frame); row.pack(fill='x')
        ttk.Label(row, text='Take profit %').pack(side='left')
        self.tp_entry = ttk.Entry(row, width=7)
        self.tp_entry.insert(0, '50')
        self.tp_entry.pack(side='left', padx=5)
        ttk.Label(row, text='Stop loss %').pack(side='left')
        self.sl_entry = ttk.Entry(row, width=7)
        self.sl_entry.insert(0, '50')
        self.sl_entry.pack(side='left', padx=5)
        ttk.Label(row, text='Market wait time').pack(side='left')
        self.market_wait_time = ttk.Entry(row, width=7)
        self.market_wait_time.insert(0, '12')
        self.market_wait_time.pack(side='left', padx=5)
        row = ttk.Frame(frame); row.pack(fill='x')
        ttk.Label(row, text='Minimum contract price: ').pack(side='left')
        self.minimum_contract_price = ttk.Entry(row, width=7)
        self.minimum_contract_price.insert(0, '0.3')
        self.minimum_contract_price.pack(side='left', padx=5)

    def toggle_execution_loop(self):
        self.save_settings_to_file()
                
        try:
            ticker, multiplier, tp, sl, api, bal_min, bal_max, estimation_method, starting_intent, market_wait_time, minimum_contract_price = self.get_execution_loop_param()
        except Exception as exc:
            self.send_error('Error: ', exc)

        if self.loop_running == True:
            self.write_to_machine('Halting')
            self.loop_thread.set()
            self.loop_running = False
            self.reenable_all_ui_buttons()
            self.execute_loop_button.config(text="Execute")
            return

        interval = Decimal(5.0)

        try: 
            interval = Decimal(self.sec_entry.get().strip())
        except:
            self.write_to_machine('Interval entered invalid, 5.0 automatically set.')

        self.loop_thread.clear()
        self.loop_running = True
        self.disable_all_ui_buttons()
        self.execute_loop_button.config(text="Halt")

        def worker():
            try:
                self.execution_loop(interval=interval, series_ticker=ticker, multiplier=multiplier, take_profit_percentage=tp, stop_loss_percentage=sl, api=api, minimum_balance=bal_min, maximum_balance=bal_max, starting_intent=starting_intent, estimation_method=estimation_method, market_wait_time=market_wait_time, minimum_contract_price=minimum_contract_price)
            except Exception as exc:
                self.send_error('Error: ', exc)          
            finally:
                self.loop_index = 0
                self.loop_thread.set()
                self.reenable_all_ui_buttons()
                self.execute_loop_button.config(text="Execute")
                self.exit_running = False
                self.root.after(0, lambda: None)
        threading.Thread(target=worker, daemon=True).start()

    def save_settings_to_file(self):
        settings = {
            "kelly_fraction": self.kelly_fraction.get(),
            "min_bal": str(self.bal_min_entry.get().strip()),
            "max_bal": str(self.bal_max_entry.get().strip()),
            "tp_entry": str(self.tp_entry.get().strip()),
            "sl_entry": str(self.sl_entry.get().strip()),
            "estimation_method": str(self.estimation_method.get()),
            "buy_or_sell": str(self.monitor_side.get()),
            "series_ticker": str(self.series_ticker_entry.get()),
            "market_wait_time": str(self.market_wait_time.get()),
            "minimum_contract_price": str(self.minimum_contract_price.get())
        }

        with open(self.settings_file, "w", encoding="utf-8") as file:
            json.dump(settings, file, indent=4)

    def load_settings(self):
        if not self.settings_file.exists():
            return
        
        try:
            with open(self.settings_file, "r", encoding="utf-8") as file:
                settings = json.load(file)

            self.minimum_contract_price.delete(0, tk.END)
            self.minimum_contract_price.insert(
                            0, settings.get("minimum_contract_price","")
                        )
            
            self.market_wait_time.delete(0, tk.END)
            self.market_wait_time.insert(
                0, settings.get("market_wait_time","")
            )

            self.bal_min_entry.delete(0, tk.END)
            self.bal_min_entry.insert(
                0, settings.get("min_bal", "")
            )

            self.bal_max_entry.delete(0, tk.END)
            self.bal_max_entry.insert(
                0, settings.get("max_bal", "")
            )

            self.tp_entry.delete(0, tk.END)
            self.tp_entry.insert(
                0, settings.get("tp_entry", "")
            )

            self.sl_entry.delete(0, tk.END)
            self.sl_entry.insert(
                0, settings.get("sl_entry", "")
            )

            series_ticker = settings.get("series_ticker")
            if series_ticker in ("KXBTC15M",
                                    "KXETH15M","KXSOL15M",
                                    "KXXRP15M"):
                self.series_ticker_entry.set(series_ticker)

            self.monitor_side.set(settings.get("buy_or_sell", 'buy'))

            estimation_method = settings.get("estimation_method")
            if estimation_method in ("Standard Logistical", "Monte Carlo", "Garche", "Empirical"):
                self.estimation_method.set(estimation_method)

            kelly_fraction = settings.get("kelly_fraction")
            if kelly_fraction in ("Quarter (25%)", "Half (50%)", "Full (100%)"):
                self.kelly_fraction.set(kelly_fraction)

        except (OSError, ValueError) as exc:
            self.send_error('Error: ',exc)

    def get_execution_loop_param(self):
        if not self.parent_app.api:
            self.send_error('Error: ', 'Not connected to API.')
        api = self.parent_app.api
        ticker = self.series_ticker_entry.get().strip()

        if not ticker:
            raise ValueError('Ticker not set.')

        kelly_fraction = self.kelly_fraction.get()
        if kelly_fraction == "Full (100%)":
            multiplier = 1.0

        elif kelly_fraction == "Half (50%)":
            multiplier = 0.5

        elif kelly_fraction == "Quarter (25%)":
            multiplier = 0.25

        try:
            tp = Decimal(self.tp_entry.get()) / 100
            sl = Decimal(self.sl_entry.get()) / 100

            if not all(v.is_finite() for v in (tp, sl)) or tp <= 0 or not 0 < sl:
                raise ValueError('tp and sl invalid.')
        except (InvalidOperation, ValueError):
            raise ValueError('tp and sl invalid.')

        balance = Decimal(self.parent_app.balance)

        try: 
            bal_min = Decimal(str(self.bal_min_entry.get().strip()))
            bal_max = Decimal(str(self.bal_max_entry.get().strip()))
        except (InvalidOperation, ValueError):
                raise ValueError('bal_min and bal_max invalid.')

        if not all(v.is_finite() for v in (bal_min, bal_max)) or not bal_min < balance or not bal_max > balance:
            raise ValueError('bal_min and bal_max invalid.')

        estimation_method = self.estimation_method.get()

        starting_intent = self.monitor_side.get()

        market_wait_time = Decimal(str(self.market_wait_time.get()))

        minimum_contract_price = Decimal(str(self.minimum_contract_price.get()))

        return ticker, multiplier, tp, sl, api, bal_min, bal_max, estimation_method, starting_intent, market_wait_time, minimum_contract_price

    def reenable_all_ui_buttons(self):
        self.sec_entry.configure(state='normal')
        self.kelly_fraction_combo.configure(state='normal')
        self.series_ticker_entry_combo.configure(state='normal')
        self.tp_entry.configure(state='normal')
        self.sl_entry.configure(state='normal')
        self.bal_max_entry.configure(state='normal')
        self.bal_min_entry.configure(state='normal')
        self.button_one.configure(state='normal')
        self.button_two.configure(state='normal')
        self.estimation_method_combo.configure(state='normal')
        self.market_wait_time.configure(state='normal')
        self.minimum_contract_price.configure(state='normal')

    def disable_all_ui_buttons(self):
        self.sec_entry.configure(state='disabled')
        self.kelly_fraction_combo.configure(state='disabled')
        self.series_ticker_entry_combo.configure(state='disabled')
        self.tp_entry.configure(state='disabled')
        self.sl_entry.configure(state='disabled')
        self.bal_max_entry.configure(state='disabled')
        self.bal_min_entry.configure(state='disabled')
        self.bal_min_entry.configure(state='disabled')
        self.button_one.configure(state='disabled')
        self.button_two.configure(state='disabled')
        self.estimation_method_combo.configure(state='disabled')
        self.market_wait_time.configure(state='disabled')
        self.minimum_contract_price.configure(state='disabled')

    def execution_loop(self, interval, series_ticker, 
                       multiplier, take_profit_percentage, stop_loss_percentage, 
                       api, minimum_balance, maximum_balance, starting_intent,
                       estimation_method, market_wait_time, minimum_contract_price):
        intent = starting_intent

        self.write_to_machine(f"Began execution with {multiplier:.2f} kelly wager multiplier, {series_ticker} TICKER, {(take_profit_percentage*100):.2f}% take profit, {(stop_loss_percentage*100):.2f}% stop loss amount, ${minimum_balance:.2f} minimum, and ${maximum_balance:.2f} max.")

        while not self.loop_thread.wait(interval):
            if Decimal(self.parent_app.balance) <= minimum_balance or (Decimal(self.parent_app.balance) >= maximum_balance):
                return

            if intent == INTEND_BUY:
                try:
                    self.write_to_machine(f'Intent: {intent}')
                    market_data, market_ticker = self.get_market_data_and_market_ticker(api, series_ticker)
                    self.write_to_machine(f'Market ticker: {market_ticker}')
                    if not self.check_wait_time(market_data,15 - market_wait_time):
                        self.write_to_machine("Waiting...")
                        continue
                    self.verify_market_positions(api,market_ticker,intent)
                    up_estimate, down_estimate = self.get_win_estimates(estimation_method,market_data,series_ticker)
                    self.write_to_machine(f'UP win estimate: {up_estimate:.2f}%; DOWN win estimate: {down_estimate:.2f}%')
                    up_price, down_price = self.get_contract_price_in_cents(market_data)
                    if any(price is None or not 0 < price < 100 for price in (up_price, down_price)):
                        self.write_to_machine("Waiting for valid YES and NO ask quotes.")
                        continue
                    self.write_to_machine(f'UP price: ${(up_price / 100):.2f}; DOWN price ${(down_price / 100):.2f}')
                    up_wager, down_wager = self.get_wagers_in_dollars(up_price,down_price,up_estimate,down_estimate,self.parent_app.balance,multiplier)
                    self.write_to_machine(f'UP wager: ${up_wager:.2f}; DOWN wager: ${down_wager:.2f}')
                    wager, limit, side = self.select_preferred_side(up_wager,down_wager,up_price,down_price, minimum_contract_price, up_estimate, down_estimate)
                    if limit:
                        self.write_to_machine(f'Wager: ${wager:.2f}; Limit: ${(limit/100):.2f}; Side: {side}')
                    count, limit = self.get_contract_count(wager, limit)
                    self.write_to_machine(f'Count: {count:.2f}; Adjusted limit: ${limit}')
                    self.verify_index_balance(api, market_ticker, count * limit)
                    self.write_to_machine("Balance verified.")
                    fill_count = self.attempt_order(api, side, limit, market_ticker, count, intent, False)
                    self.write_to_machine(f'Fill count: {fill_count}')
                    self.review_attempt(fill_count, side, limit, market_ticker)
                    intent = INTEND_SELL
                    continue
                except Exception as exc:
                    self.write_to_machine(f'{exc} Restarting.')
                    continue
                except ValueError as e:
                    self.write_to_machine(f'{e} Restarting.')
                    continue
            else:
                #enable button
                try:
                    self.write_to_machine(f'Intent: {intent}')
                    side, market_ticker = self.load_program_order_history()
                    self.write_to_machine(f'Market ticker: {market_ticker}')
                    market_data, _ = self.get_market_data_and_market_ticker(api, series_ticker)
                    self.verify_market_positions(api, market_ticker,INTEND_SELL)
                    bid, count = self.get_current_bid_and_count(api, market_ticker, side)
                    up_estimate, down_estimate = self.get_win_estimates(estimation_method,market_data, series_ticker)
                    estimate = up_estimate if side == SIDE_UP else down_estimate
                    self.review_bid(take_profit_percentage, stop_loss_percentage, bid, estimate)
                    #api, side, bid, market_ticker, count, intent
                    fill_count = self.attempt_order(api, side, bid, market_ticker, count, intent, True)
                    #self.write_to_machine(f'{fill_count}')
                    self.review_sell(fill_count, count)
                    self.write_to_machine(f'restarting on {intent}.')
                    intent = INTEND_BUY
                    continue
                except MonitorStateError:
                    intent = INTEND_BUY
                    self.write_to_machine(f'Restarting on {intent}.')
                    continue
                except Exception as exc:
                    self.write_to_machine(f'{exc} Restarting.')
                    continue
                except ValueError as e:
                    self.write_to_machine(f'{e} Restarting.')
                    continue
        return

    def review_sell(self, fill_count, qty):
        if not (fill_count > 0.0):
            raise ValueError(f'Failed to sell, restarting loop.')
        else:
            new_count = qty - fill_count
            self.write_to_machine(f'Sold {fill_count} contracts. {new_count} left.')
            self.save_program_order_history(self.last_order_side, self.last_order_price, new_count, self.last_order_market_ticker)

            if (new_count <= 0.0):
                raise MonitorStateError("All contracts sold or unavailable.")
            else:
                raise ValueError("Unsettled contracts still available in position.")

    def get_market_data_and_market_ticker(self, api, series_ticker):
        markets = api.markets(series_ticker)['markets']
        market_data = markets[0]
        market_ticker = market_data['ticker']
        return market_data, market_ticker

    def verify_market_positions(self, api, market_ticker, intent):
        positions = api.get_pages('/portfolio/positions', 'market_positions', {'ticker': market_ticker})

        position_present = False
        for position in positions:
            position_present = True
            
        if position_present == False:
            if intent == INTEND_SELL:
                #print("FJKWASJ")
                raise MonitorStateError()
            else:
                return
        else:
            if intent == INTEND_BUY:
                raise Exception("Order already exists.")

        position = positions[0]
        market_exposure = Decimal(str(position['market_exposure_dollars']))
            
        if market_exposure > 0.0:
            if intent == INTEND_SELL:
                return
            else:
                raise Exception()
        else:
            if intent == INTEND_SELL:
                #print("WAA")
                raise MonitorStateError()
            else:
                return
        return

    def get_win_estimates(self, estimation_method, market_data, series_ticker):
        if (estimation_method == 'Standard Logistical'):
            estimator = ChanceEstimator()
            up_win_estimate = estimator.estimate(market_data, SIDE_UP)
        elif (estimation_method == 'Monte Carlo'):
            estimator = MonteCarloEstimator()
            up_win_estimate = estimator.estimate(market_data, SIDE_UP)
        elif (estimation_method == 'Garche'):
            estimator = GARCHEstimator()
            up_win_estimate = estimator.estimate(market_data, SIDE_UP)
        else:
            estimator = UpDown(self.parent_app.api, series_ticker)
            up_win_estimate = estimator.report()

        #up_win_estimate = estimator.estimate(market_data, SIDE_UP)

        return up_win_estimate, 1 - up_win_estimate

    def get_contract_price_in_cents(self, market_data):
        up_price_cents = market_price_cents(market_data, SIDE_UP)
        down_price_cents = market_price_cents(market_data, SIDE_DOWN)
        return up_price_cents, down_price_cents

    def get_wagers_in_dollars(self, up_price, down_price, up_estimate, down_estimate, balance, multiplier):
        kelly_calculator = KellyCalculator()
        kelly_up_wager = kelly_calculator.calculate(up_estimate, up_price, DEFAULT_FEE_CENTS, balance, multiplier)
        kelly_down_wager = kelly_calculator.calculate(down_estimate, down_price, DEFAULT_FEE_CENTS, balance, multiplier)

        return kelly_up_wager, kelly_down_wager

    def select_preferred_side(self, kelly_up_wager, kelly_down_wager, up_price, down_price, minimum_contract_price, up_estimate, down_estimate):
        up_price_cents = Decimal(up_price)/100
        down_price_cents = Decimal(down_price)/100

        up_edge = Decimal(up_estimate) - up_price_cents
        down_edge = Decimal(down_estimate) - down_price_cents

        if (up_edge > down_edge) and (up_edge > 0):
            if (up_price_cents < minimum_contract_price):
                raise Exception(f"${up_price_cents:.2f} < ${minimum_contract_price:.2f}")
            else:
                return kelly_up_wager, up_price, SIDE_UP
        elif (down_edge > up_edge) and (down_edge > 0):
            if (down_price_cents < minimum_contract_price):
                raise Exception(f"${down_price_cents:.2f} < ${minimum_contract_price:.2f}")
            else:
                return kelly_down_wager, down_price, SIDE_DOWN
        else:
            raise Exception('No edge.')

    def get_contract_count(self, selected_wager, selected_price):
        wager = Decimal(selected_wager)
        limit = Decimal(selected_price)
        fee = Decimal(DEFAULT_FEE_CENTS)/100
        
        first_non_finite = next((value for value in (wager, limit, fee) if not value.is_finite()), None)
        if first_non_finite is not None:
            raise ValueError(f"Invalid value given: {first_non_finite}.")
        if not (wager > 0 and 0 < limit < 100 and fee >= 0):
            raise ValueError("Invalid value given.")
        
        quantized_limit = limit.quantize(Decimal("0.01"))
        limit = quantized_limit / 100
        limit = limit + fee
        count = Decimal(wager / limit)

        if count <= 0:
            raise ValueError("Contract count < 1.")

        if (limit < 0.08) or (limit > 0.93):
            raise ValueError("Limit < 0.08.")

        return count, limit

    def verify_index_balance(self, api, market_ticker, estimated_total):
        self.write_to_machine("Checking for sufficient funds in index...")
        index = api.market(market_ticker)["exchange_index"] 
        balances_by_exchange = {
            entry["exchange_index"]: Decimal(entry["balance"])
            for entry in self.parent_app.portfolio.get("balance_breakdown", [])
        }
        index_balance = balances_by_exchange.get(index)
        required = estimated_total
        shortfall = (required - index_balance).quantize(Decimal("0.0001"), rounding=ROUND_UP)
        candidates = [(amount, source) for source, amount in balances_by_exchange.items() if source != index and amount >= shortfall]
        _, source = max(candidates)

        transfer_id = str(uuid4())

        if index_balance < estimated_total:
            self.write_to_machine("Initiating transfer...")
            api.transfer_between_indexes(source, index, shortfall, transfer_id)
            self.write_to_machine("Transferred.")
        else:
            self.write_to_machine("Sufficient funds held. Proceeding...")
        return

    def attempt_order(self, api, selected_side, selected_limit, market_ticker, count, intent, reduce):
        client_order_id = str(uuid4()) 
        side = selected_side
        limit = selected_limit

        if intent == INTEND_SELL:
            side = "down" if selected_side == "up" else "down"
            limit = Decimal("1") - limit

        order_result = api.make_order(market_ticker, side, count, limit, client_order_id, IMMEDIATE_OR_CANCEL, reduce)

        return Decimal(str(order_result['fill_count']))

    def review_attempt(self, fill_count, selected_side, selected_limit, market_ticker):
        if not (fill_count > 0.0):
            raise Exception('Failed to buy.')

        self.save_program_order_history(selected_side, selected_limit, fill_count, market_ticker)
        return

    def get_current_bid_and_count(self, api, market_ticker, side_to_sell):
        count = Decimal(str(self.last_order_count))
        bid, liquidity = api.executable_bid(market_ticker, side_to_sell)

        if bid is None:
            raise Exception("Monitoring: no executable bid.")

        sellable_qty = min(count, liquidity).quantize(Decimal('0.01'), rounding='ROUND_DOWN')

        if sellable_qty <= 0:
            raise Exception(f'Liquidity conflict in bid. Continuing. Count is {count} and liquidity is {liquidity}.')
    
        return bid, sellable_qty

    def review_bid(self, tp, sl, bid, estimate):
        original_price = Decimal(str(self.last_order_price))
        target = original_price * (1 + tp)
        stop = original_price * (1 - sl)
        percent_change = ((bid/original_price) - 1)
        self.write_to_machine(f'Current price: ${bid:.2f}; {percent_change * 100:.2f}%;')
        self.last_order_price_change.config(text=f'${bid:.2f} ({percent_change * 100:.2f}%)')
        self.win_estimate.config(text=f'Estimated win chance: {estimate * 100:.2f}%')
        if percent_change < 0:
            self.last_order_price_change.config(foreground="red")
        else:
            self.last_order_price_change.config(foreground="green")
        if stop < bid < target:
            raise Exception(f'Holding.')

    def save_program_order_history(self, side, price, count, market):
        last_order = {
            "side": str(side),
            "price": str(price),
            "count": str(count),
            "market": str(market),
        }

        with open(self.order_file, "w", encoding="utf-8") as file:
            json.dump(last_order, file, indent=4)

    def load_program_order_history(self):
        if not self.order_file.exists(): 
            return None, None

        try:
            with open(self.order_file, "r", encoding="utf-8") as file:
                last_order_file = json.load(file)

            self.last_order_side = last_order_file.get("side", "")
            self.last_order_market_ticker = last_order_file.get("market", "")
            self.last_order_count = last_order_file.get("count", "")
            self.last_order_price = last_order_file.get("price", "")

            self.last_order_side_label.config(text=f"Side: {last_order_file.get("side", "")}")
            self.last_order_price_label.config(text=f"Price: {last_order_file.get("price", "")}")
            self.last_order_count_label.config(text=f"Count: {last_order_file.get("count", "")} (Total: ${(Decimal(self.last_order_count) * Decimal(self.last_order_price)):.2f})")
            self.last_order_market_label.config(text=f"Ticker: {last_order_file.get("market", "")}")

            return self.last_order_side, self.last_order_market_ticker
        except (OSError, ValueError) as exc:
            return None,None
    
    def build_last_order_view_ui(self):
        frame = ttk.LabelFrame(self.panel, text='View last order (Made in program)', padding=10)
        frame.pack(fill='x', pady=5)
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_side_label = ttk.Label(row, text='Side: -')
        self.last_order_side_label.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_price_label = ttk.Label(row, text='Contract price: -')
        self.last_order_price_label.pack(side='left')
        self.last_order_price_change = ttk.Label(row, text='Current: - ( - )')
        self.last_order_price_change.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.win_estimate = ttk.Label(row, text='Estimated win chance: -')
        self.win_estimate.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_count_label = ttk.Label(row, text='Count: -')
        self.last_order_count_label.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_market_label = ttk.Label(row, text='Ticker: -')
        self.last_order_market_label.pack(side='left')
    
    def build_machine_text_box_ui(self):
        frame = ttk.LabelFrame(self.panel, text='Process text', padding=10)
        frame.pack(fill='x', pady=7)
        row = ttk.Frame(frame); row.pack(fill='x')
        self.app_text = tk.Text(row, height=70)
        self.app_text.pack(fill='both', expand=True)

    def write_to_machine(self, text):
        self.app_text.configure(state='normal')
        self.app_text.insert(1.0, f'[{dt.datetime.now(dt.timezone.utc)}] {text}\n')

    def send_error(self, head, text):
        self.write_to_machine(text)
        messagebox.showinfo(head, text)
        raise ValueError(text)

    def check_wait_time(self, market_data, wait_time):
        minutes_remaining = self.get_minutes_remaining(market_data)
        self.write_to_machine(f'Minutes left: {minutes_remaining:.2f}')
        if (wait_time > minutes_remaining):
            return True
        return False

    def get_minutes_remaining(self, market_data):
        close_time = datetime.fromisoformat(
            market_data["close_time"].replace("Z", "+00:00")
        )

        current_time = datetime.now(timezone.utc)

        return max(0, (close_time - current_time).total_seconds() / 60)


class MonitorStateError(Exception):
    """Raised when state 2 call results in an error indicating wrong state choice."""
    pass

class ChangeMarketError(Exception):
    pass

class LoopApp:
    def __init__(self, root):
        self.root = root
        self.root.title('Crypto 15M Market Kalshi Bot')
        self.root.state('zoomed')
        self.root.minsize(680, 450)    
        self.api = None
        self.balance = 0

        self.refresh_thread = threading.Event()
        self.refresh_running = False
        self.portfolio = None

        self.build_ui()

        self.machine_a = LoopMachine(root, self.panel2, self, MACHINE_A_SETTINGS_FILE, MACHINE_A_ORDER_HISTORY_FILE)
        self.machine_b = LoopMachine(root, self.panel3, self, MACHINE_B_SETTINGS_FILE, MACHINE_B_ORDER_HISTORY_FILE)
        self.machine_c = LoopMachine(root, self.panel4, self, MACHINE_C_SETTINGS_FILE, MACHINE_C_ORDER_HISTORY_FILE)
        self.machine_d = LoopMachine(root, self.panel5, self, MACHINE_D_SETTINGS_FILE, MACHINE_D_ORDER_HISTORY_FILE)

        self.load_settings()

    def run_worker(self, job, success, error=None):
        def worker():
            try:
                result = job()
            except Exception as exc:
                self.root.after(0, lambda e=str(exc):
                                (error(e) if error else self.send_error(e)))
            else:
                self.root.after(0, lambda result=result: success(result))
        threading.Thread(target=worker, daemon=True).start()

    def build_ui(self):
        self.build_layout()
        self.build_auth()

    def build_layout(self):
        self.main_frame = ttk.Frame(root)
        self.main_frame.pack(fill="both", expand=True, padx=5, pady=5)
        self.main_frame.columnconfigure(0, weight=1)
        self.main_frame.rowconfigure(1, weight=1)

        self.panel1 = ttk.Frame(self.main_frame)
        self.panel1.grid(row=0, column=0, sticky="ew", pady=(0, 5))

        self.markets_frame = ttk.Frame(self.main_frame)
        self.markets_frame.grid(row=1, column=0, sticky="nsew")
        self.markets_frame.rowconfigure(0, weight=1)

        self.panel2 = ttk.Frame(self.markets_frame)
        self.panel3 = ttk.Frame(self.markets_frame)
        self.panel4 = ttk.Frame(self.markets_frame)
        self.panel5 = ttk.Frame(self.markets_frame)

        for column, panel in enumerate(
        (self.panel2, self.panel3, self.panel4, self.panel5)
        ):
            self.markets_frame.columnconfigure(column, weight=1, uniform="markets")
            panel.grid(row=0, column=column, sticky="nsew", padx=2)

    def start_refresh(self, api):
        self.refresh_running = True

        def worker():
            try:
                self.refresh_loop(api, 5)
            except Exception as exc:
                self.send_error('Error: ', exc)          
            finally:
                self.refresh_thread.set()
                self.refresh_running = False
                self.root.after(0, lambda: None)
        threading.Thread(target=worker, daemon=True).start()

    def refresh_loop(self, api, interval):
        while not self.refresh_thread.wait(interval):
            try:
                self.refresh_balance(api)
            except Exception:
                continue
            continue

    def build_auth(self):
        frame = ttk.LabelFrame(self.panel1, text='Kalshi API connection', padding=10)
        frame.pack(fill='x', pady=6)
        self.balance_label = ttk.Label(frame, text='Available balance: —', font=('Segoe UI', 14, 'bold'))
        self.balance_label.pack(anchor='w')

        row = ttk.Frame(frame); row.pack(fill='x', pady=5)
        self.last_updated_label = ttk.Label(row, text='Last updated: -')
        self.last_updated_label.pack(side='left')
        
        row = ttk.Frame(frame); row.pack(fill='x', pady=5)
        
        ttk.Label(row, text='Environment:', width=14).pack(side='left')
        self.environment = tk.StringVar(value='Production')
        self.environment_combo_box = ttk.Combobox(row, textvariable=self.environment, values=['Production', 'Demo'],state='readonly', width=15)
        self.environment_combo_box.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=3)
        ttk.Label(row, text='API Key ID:', width=14).pack(side='left')
        self.api_key_entry = ttk.Entry(row,width=30,show='*')
        self.api_key_entry.pack(side='left', fill='x', expand=False)
        row = ttk.Frame(frame); row.pack(fill='x', pady=3)
        ttk.Label(row, text='PEM Path:', width=14).pack(side='left')
        self.private_key_path_entry = ttk.Entry(row, width=30)
        self.private_key_path_entry.pack(side='left', fill='x', expand=False)
        self.browse_button = ttk.Button(row, text="Browse…", command=self.browse_pem)
        self.browse_button.pack(side="left", padx=(6, 0))
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.connect_button = ttk.Button(row, text='Connect', command=self.connect_to_api)
        self.connect_button.pack(side='left')
        self.api_connection_label = ttk.Label(row, text='Not connected', foreground='chocolate1')
        self.api_connection_label.pack(side='left', padx=12)

    def connect_to_api(self):
        api_key = self.api_key_entry.get().strip()
        private_path = self.private_key_path_entry.get().strip()
        env = self.environment.get()

        self.api_connection_label.config(text='Connecting…')
        def job():
            api = API(api_key, private_path, env)
            self.refresh_balance(api)
            return api
        def success(result):
            self.api = result
            self.api_connection_label.config(text='Connected')
            self.connect_button.configure(state='disabled')
            self.save_settings()
            if self.refresh_running == False:
                self.start_refresh(self.api)
        self.run_worker(job, success,
                        lambda error: (self.api_connection_label.config(text='Not connected'),
                                        self.send_error('Error: ', error)))

    def refresh_balance(self, api):
        self.portfolio = api.get('/portfolio/balance')
        balance = self.portfolio['balance'] / 100
        if not balance:
            raise ValueError('Balance cannot be retrieved')
        self.balance_label.config(text=f'Available balance: ${balance:.2f}')
        self.last_updated_label.config(text=f'Last updated (UTC): {dt.datetime.now(dt.timezone.utc)}')
        self.balance = balance

    def save_settings(self):
            settings = {
                "kalshi_api_key": self.api_key_entry.get().strip(),
                "pem_path": self.private_key_path_entry.get().strip(),
                "environment": self.environment.get(),
            }
    
            with open(SETTINGS_FILE, "w", encoding="utf-8") as file:
                json.dump(settings, file, indent=4)
    
    
    def load_settings(self):
        if not SETTINGS_FILE.exists():
            return

        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as file:
                settings = json.load(file)

            environment = settings.get("environment")
            if environment in ("Demo", "Production"):
                self.environment.set(environment)

            self.api_key_entry.delete(0, tk.END)
            self.api_key_entry.insert(
                0, settings.get("kalshi_api_key", "")
            )

            self.private_key_path_entry.delete(0, tk.END)
            self.private_key_path_entry.insert(
                0, settings.get("pem_path", "")
            )

        except (OSError, ValueError) as exc:
            self.send_error('Error: ',exc)

    def send_error(self, head, text):
        messagebox.showinfo(head, text)
        raise ValueError(text)

    def browse_pem(self):
        path = filedialog.askopenfilename(
            title="Select Kalshi private key PEM",
            filetypes=[("PEM files", "*.pem"), ("All files", "*.*")]
        )
        if path:
            self.private_key_path_entry.delete(0, "end")
            self.private_key_path_entry.insert(0, path)

if __name__ == '__main__':
    root = tk.Tk()
    app = LoopApp(root)
    root.mainloop()