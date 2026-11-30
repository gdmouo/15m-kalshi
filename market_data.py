import re
import math
import datetime as dt
import requests
import statistics

from config import (
    SUPPORTED_CRYPTO,
    COINBASE_URL,
    SIDE_UP,
    utc_datetime
)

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
            'DOGE': r'\b(?:DOGE|Dogecoin)\b',
            'ZEC': r'\b(?:ZEC|Zcash)\b',
            'NEAR': r'\bNEAR\s+Protocol\b|(?-i:\bNEAR\b)',
            'HYPE': r'\bHyperliquid\b|(?-i:\bHYPE\b)'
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