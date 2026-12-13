import numpy as np
from datetime import datetime, timezone
import time
import requests

from config import (
    COINBASE_URL
)

class CoinbaseAPI:
    def __init__(self):
        self.session = requests.Session()
    def get_candles(self, series, lookback_hours=24):
        match series:
            case "KXBTC15M":
                tag = "BTC"
            case "KXETH15M":
                tag = "ETH"
            case "KXSOL15M":
                tag = "SOL"
            case "KXXRP15M":
                tag = "XRP"

        #current time in seconds rounded down to nearest minute
        end = int(time.time()) // 60 * 60

        #subtracts current time by lookback hours in seconds (3600 = seconds in an hour)
        start = end - lookback_hours * 3600
        window_start = start

        candles = {}

        while start < end:
            # Coinbase allows up to 300 candles per request
            #start + 299 candles * (granularity)
            batch_end = min(start + 299 * 60, end)

            start_iso = datetime.fromtimestamp(
                start, timezone.utc
            ).isoformat()

            end_iso = datetime.fromtimestamp(
                batch_end, timezone.utc
            ).isoformat()

            response = self.session.get(
                COINBASE_URL + f"/products/{tag}-USD/candles",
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
            if start < end:
                time.sleep(0.15)

        ordered = sorted(candles.values(), key=lambda c: c[0])

        if len(ordered) < 30:
            raise RuntimeError("Not enough historical candles")

        timestamps = np.array([c[0] for c in ordered])

        expected = np.arange(window_start, end, 60)
        if not np.array_equal(timestamps, expected):
            raise RuntimeError("Missing historical candles")

        return np.array(
            [c[4] for c in ordered],
            dtype=float
        )

    def get_imbalance(self,symbol="KXBTC15M", depth=10):
        match symbol:
            case "KXBTC15M":
                tag = "BTC"
            case "KXETH15M":
                tag = "ETH"
            case "KXSOL15M":
                tag = "SOL"
            case "KXXRP15M":
                tag = "XRP"
        url = f"https://api.exchange.coinbase.com/products/{tag}-USD/book"
    
        response = self.session.get(
            url,
            params={"level": 2},
            timeout=10
        )
        response.raise_for_status()
        book = response.json()

        bids = book["bids"][:depth]
        asks = book["asks"][:depth]

        bid_volume = sum(float(b[1]) for b in bids)
        ask_volume = sum(float(a[1]) for a in asks)

        total = bid_volume + ask_volume

        return {
            "symbol": symbol,
            "bid_volume": bid_volume,
            "ask_volume": ask_volume,
            "imbalance": (
                (bid_volume - ask_volume) / total
                if total else None
            )
        }