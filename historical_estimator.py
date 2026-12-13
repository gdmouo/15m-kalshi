import numpy as np
from datetime import datetime, timezone
import time
import requests
import sys
from pathlib import Path
import json
from decimal import Decimal

COINBASE_URL = 'https://api.exchange.coinbase.com'
SECONDS_IN_DAY = 86400
SECONDS_IN_HOUR = 3600
HOURS_IN_YEAR = 8760

if getattr(sys, "frozen", False):
    project_dir = Path(sys.executable).resolve().parent.parent
else:
    project_dir = Path(__file__).resolve().parent

files_dir = project_dir

project_root = Path(__file__).resolve().parent

class HistoricalCoinbaseEstimatorVAGINA:
    def __init__(self, series):
        self.session = requests.Session()

        match series:
            case "KXBTC15M":
                tag = "btc"
            case "KXETH15M":
                tag = "eth"
            case "KXSOL15M":
                tag = "sol"
            case "KXXRP15M":
                tag = "xrp"

        self.minute_records = project_dir / f"files/.{tag}_minute.json"
        self.daily_records = project_dir / f"files/.{tag}_daily.json"
        self.hourly_records = project_dir / f"files/.{tag}_hourly.json"

        self.minute_candles = self.get_saved_candles(self.minute_records)
        self.daily_candles = self.get_saved_candles(self.daily_records)
        self.hourly_candles = self.get_saved_candles(self.hourly_records)
        
    def get_candle_lookahead(self, series, start_time, granularity, lookahead_seconds):
        match series:
            case "KXBTC15M":
                tag = "BTC"
            case "KXETH15M":
                tag = "ETH"
            case "KXSOL15M":
                tag = "SOL"
            case "KXXRP15M":
                tag = "XRP"

        start = start_time + lookahead_seconds
        end = start + 2 * granularity

        start_iso = datetime.fromtimestamp(
            start, timezone.utc
        ).isoformat()

        end_iso = datetime.fromtimestamp(
            end, timezone.utc
        ).isoformat()

        response = self.session.get(
            COINBASE_URL + f"/products/{tag}-USD/candles",
            params={
                "granularity": granularity,
                "start": start_iso,
                "end": end_iso
            },
            timeout=15
        )

        response.raise_for_status()
        candle = response.json()[0]

        timestamp = candle[0]
        low = candle[1]
        high = candle[2]
        start = candle[3]
        close = candle[4]
        result = {
                "time": str(timestamp),
                "low": str(low),
                "high": str(high),
                "start": str(start),
                "close": str(close)
            }
        return result

    def get_saved_candles(self, file_path):
        if file_path.exists() and file_path.stat().st_size > 0:
            with open(file_path, "r", encoding="utf-8") as file:
                data = json.load(file)
        else:
            data = []  # Start with an empty list if missing or empty

        dict = {item["time"]: item for item in data}

        return dict

    def save_objects_to_file(self, dict, file_path):
        data = []

        for candle in dict.values():
            timestamp = candle['time']
            low = candle['low']
            high = candle['high']
            start = candle['start']
            close = candle['close']
            data.append(
                {
                    "time": str(timestamp),
                    "low": str(low),
                    "high": str(high),
                    "start": str(start),
                    "close": str(close)
                }
            )

        with open(file_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)

    def lookahead(self, series, start_time, granularity, lookahead_hours=24):
        match series:
            case "KXBTC15M":
                tag = "BTC"
            case "KXETH15M":
                tag = "ETH"
            case "KXSOL15M":
                tag = "SOL"
            case "KXXRP15M":
                tag = "XRP"

        start = start_time
        end = start + lookahead_hours * 3600

        candles = {}

        while start < end:
            # Coinbase allows up to 300 candles per request
            batch_end = min(start + 299 * granularity,end)

            start_iso = datetime.fromtimestamp(
                start, timezone.utc
            ).isoformat()

            end_iso = datetime.fromtimestamp(
                batch_end, timezone.utc
            ).isoformat()

            response = self.session.get(
                COINBASE_URL + f"/products/{tag}-USD/candles",
                params={
                    "granularity": granularity,
                    "start": start_iso,
                    "end": end_iso
                },
                timeout=15
            )

            response.raise_for_status()

            for candle in response.json():
                timestamp = candle[0]
                # Exclude unfinished candles
                if start <= timestamp < end:
                    candles[timestamp] = candle

            start = batch_end

        ordered = sorted(candles.values(), key=lambda c: c[0])
        entries = []
        for candle in ordered:
            timestamp = candle[0]
            low = candle[1]
            high = candle[2]
            start = candle[3]
            close = candle[4]
            entries.append(
                {
                    "time": str(timestamp),
                    "low": str(low),
                    "high": str(high),
                    "start": str(start),
                    "close": str(close)
                }
            )
        return entries

    def filtered_lookahead(self, series, start_time, granularity, spot, lookahead_hours=24):
        match series:
            case "KXBTC15M":
                tag = "BTC"
            case "KXETH15M":
                tag = "ETH"
            case "KXSOL15M":
                tag = "SOL"
            case "KXXRP15M":
                tag = "XRP"

        start = start_time
        end = start + lookahead_hours * 3600

        candles = {}

        while start < end:
            # Coinbase allows up to 300 candles per request
            batch_end = min(start + 299 * granularity,end)

            start_iso = datetime.fromtimestamp(
                start, timezone.utc
            ).isoformat()

            end_iso = datetime.fromtimestamp(
                batch_end, timezone.utc
            ).isoformat()

            response = self.session.get(
                COINBASE_URL + f"/products/{tag}-USD/candles",
                params={
                    "granularity": granularity,
                    "start": start_iso,
                    "end": end_iso
                },
                timeout=15
            )

            response.raise_for_status()

            for candle in response.json():
                timestamp = candle[0]
                # Exclude unfinished candles
                if start <= timestamp < end:
                    low = candle[1]
                    high = candle[2]
                    price = Decimal(str(spot))
                    if low <= price <= high:
                        candles[timestamp] = candle

            start = batch_end

        ordered = sorted(candles.values(), key=lambda c: c[0])
        entries = []
        for candle in ordered:
            timestamp = candle[0]
            low = candle[1]
            high = candle[2]
            start = candle[3]
            close = candle[4]
            entries.append(
                {
                    "time": str(timestamp),
                    "low": str(low),
                    "high": str(high),
                    "start": str(start),
                    "close": str(close)
                }
            )
        return entries

    def get_probability(self, series, spot, strike, minutes):
        price = Decimal(str(spot))

        end = int(time.time()) // 60 * 60
        start = end - HOURS_IN_YEAR/12 * 3600
        start = (start // 86400) * 86400

        start_key = str(start)
        result = self.daily_candles.get(start_key)

        if result is None:
            entries = self.lookahead(series,start,SECONDS_IN_DAY,HOURS_IN_YEAR/12)
            dict_update = {item["time"]: item for item in entries}
            self.daily_candles = self.daily_candles | dict_update
            self.save_objects_to_file(self.daily_candles, self.daily_records)

        daily_candles_month_to_now = {k: v for k, v in self.daily_candles.items() if Decimal(v['low']) <= price <= Decimal(v['high'])}
        minutes_with_price = {}

        for day in daily_candles_month_to_now.values(): 
            start = int(day['time'])
            start_key = str(start)
            result = self.hourly_candles.get(start_key)
            
            if result is None:
                entries = self.lookahead(series,start,SECONDS_IN_HOUR,24)
                dict_update = {item["time"]: item for item in entries}
                self.hourly_candles = self.hourly_candles | dict_update
                self.save_objects_to_file(self.hourly_candles, self.hourly_records)

            hourly_candles_in_day = {k: v for k, v in self.hourly_candles.items() if Decimal(v['low']) <= price <= Decimal(v['high'])}

            for hour in hourly_candles_in_day.values():
                start = int(hour['time'])
                start_key = str(start)

                result = self.minute_candles.get(start_key)

                if result is None:
                    entries = self.lookahead(series,start,60,1)
                    dict_update = {item["time"]: item for item in entries}
                    self.minute_candles = self.minute_candles | dict_update
                    self.save_objects_to_file(self.minute_candles, self.minute_records)

                minute_candles_in_hour = {k: v for k, v in self.minute_candles.items() if Decimal(v['low']) <= price <= Decimal(v['high'])}
                minutes_with_price = minutes_with_price | minute_candles_in_hour

        count = 0
        win_count = 0

        lookahead = int(minutes) * 60

        for minute in minutes_with_price.values():
            count+=1
            try:
                key = str(int(int(minute['time']) + lookahead))
                result = self.minute_candles.get(key)
                if result is None:
                    result = self.get_candle_lookahead(series,int(minute['time']),60,lookahead)
                    self.minute_candles[result['time']] = result
            except Exception:
                count-= 1
                continue
            low = Decimal(str(result['low']))
            high = Decimal(str(result['high']))
            start = Decimal(str(result['start']))
            close = Decimal(str(result['close']))
            est_avg = (low + high + start + close)/4
            if est_avg >= strike:
                win_count+= 1

        self.save_objects_to_file(self.minute_candles, self.minute_records)
    
        try:
            probability = Decimal(win_count)/Decimal(count)
            return probability
        except Exception:
            print("Poop")
            return 0

if __name__ == "__main__":
    btc = "KXBTC15M"
    coinbase_api = HistoricalCoinbaseEstimatorVAGINA(btc)
    spot = 47445.23
    strike = 47432.3
    probability = coinbase_api.get_probability(btc, spot, strike, 10)
    print(probability)