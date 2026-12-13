import asyncio
import threading
import json
from tkinter import messagebox
from sortedcontainers import SortedDict
import websockets
import math
import traceback

COINBASE_WS_URL = "wss://ws-feed.exchange.coinbase.com"

class CoinbaseWebSocket:
    def __init__(self, root, series_tickers):
        self.root = root
        self.market_tickers = {series_ticker: {} for series_ticker in series_tickers}
        self.ws_url = COINBASE_WS_URL
        self.series_tickers = series_tickers


        self.order_books = {
            ticker: {
                "bids": SortedDict(),
                "asks": SortedDict()
            }
            for ticker in series_tickers
        }

        self.order_imbalances = {
            ticker: {} for ticker in series_tickers
        }

        self.depths = [1, 5, 10, 20, 50, 100]

        stream = threading.Thread(target=self.stream_market, daemon=True)
        stream.start()

    def stream_market(self):
        try:
            asyncio.run(self.connect())
        except Exception as exc:
            self.root.after(0, lambda e=str(exc): (messagebox.showinfo('error:',e)))

    async def subscribe_to_ticker(self, websocket, tags):
        subscription = {
            "type": "subscribe",
            "product_ids": tags,
            "channels": ["ticker"]
        }
        await websocket.send(json.dumps(subscription))

    async def subscribe_to_bloop(self, websocket, tags):
        subscription = {
            "type": "subscribe",
            "product_ids": tags,
            "channels": ["level2_batch"]
        }

        await websocket.send(json.dumps(subscription))

    async def subscribe_to_matches(self, websocket, tags):
        subscription = {
            "type": "subscribe",
            "product_ids": tags,
            "channels": ["matches"]
        }
        await websocket.send(json.dumps(subscription))

    def calculate_imbalance(self, series_ticker):
        book = self.order_books[series_ticker]

        bids = book["bids"]
        asks = book["asks"]

        if not bids or not asks:
            self.order_imbalances[series_ticker] = {}
            return

        imbalances = {}

        for depth in self.depths:

            bid_volume = sum(bids.values()[-depth:])
            ask_volume = sum(asks.values()[:depth])

            total_volume = bid_volume + ask_volume

            imbalances[depth] = (
                (bid_volume - ask_volume) / total_volume
                if total_volume else None
            )

        self.order_imbalances[series_ticker] = imbalances

    def calculate_bps_imbalance(self, series_ticker, bps=5):
        book = self.order_books[series_ticker]

        bids = book["bids"]
        asks = book["asks"]

        if not bids or not asks:
            return None

        best_bid = bids.peekitem(-1)[0]
        best_ask = asks.peekitem(0)[0]

        mid_price = (best_bid + best_ask) / 2

        distance = mid_price * (bps / 10000)

        bid_volume = sum(
            bids[p]
            for p in bids.irange(minimum=mid_price - distance)
        )

        ask_volume = sum(
            asks[p]
            for p in asks.irange(maximum=mid_price + distance)
        )

        total = bid_volume + ask_volume

        return (
            (bid_volume - ask_volume) / total
            if total else None
        )

    def calculate_microprice(self, series_ticker):
        book = self.order_books[series_ticker]

        bids = book["bids"]
        asks = book["asks"]

        if not bids or not asks:
            return None

        bid_price, bid_size = bids.peekitem(-1)
        ask_price, ask_size = asks.peekitem(0)

        mid_price = (bid_price + ask_price) / 2

        microprice = (
            ask_price * bid_size +
            bid_price * ask_size
        ) / (bid_size + ask_size)

        pressure_bps = (
            (microprice - mid_price) / mid_price
        ) * 10000

        return {
            "microprice": microprice,
            "mid_price": mid_price,
            "pressure_bps": pressure_bps
        }

    async def process_message(self, message):
        """Process incoming WebSocket messages"""
        data = json.loads(message)
        msg_type = data.get("type")

        if msg_type == "ticker":
            product_id = data["product_id"]
            series = product_id.split("-", 1)[0]
            series_ticker = f'KX{series}15M'
            #product_id = data["product_id"]
            #series = product_id.split("-", 1)[0]
            #series_ticker = f'KX{series}15M'
            self.market_tickers[series_ticker] = data

        elif msg_type == "snapshot":
            product_id = data["product_id"]
            series = product_id.split("-", 1)[0]
            series_ticker = f'KX{series}15M'
            book = self.order_books[series_ticker]

            book["bids"] = SortedDict({
                float(price): float(size)
                for price, size in data["bids"]
            })

            book["asks"] = SortedDict({
                float(price): float(size)
                for price, size in data["asks"]
            })

            #self.calculate_imbalance(series_ticker)

        elif msg_type == "l2update":
            product_id = data["product_id"]
            series = product_id.split("-", 1)[0]
            series_ticker = f'KX{series}15M'
            book = self.order_books[series_ticker]

            for side, price, size in data["changes"]:
                price = float(price)
                size = float(size)

                orders = (
                    book["bids"] if side == "buy"
                    else book["asks"]
                )

                if size == 0:
                    orders.pop(price, None)
                else:
                    orders[price] = size

            #self.calculate_imbalance(series_ticker)

        elif msg_type == "match":
            size = float(data["size"])

            if data["side"] == "sell":
                buy_volume += size
            else:
                sell_volume += size

        elif msg_type == "error":
            error_code = data.get("msg", {}).get("code")
            error_msg = data.get("msg", {}).get("msg")
            print(f"Error {error_code}: {error_msg}")

    async def connect(self):
        ws_url = self.ws_url

        tags = []

        for series_ticker in self.series_tickers:
            match series_ticker:
                case "KXBTC15M":
                    tags.append("BTC-USD")
                case "KXETH15M":
                    tags.append("ETH-USD")
                case "KXSOL15M":
                    tags.append("SOL-USD")
                case "KXXRP15M":
                    tags.append("XRP-USD")

        async with websockets.connect(
            ws_url,
            ping_interval=20,
            ping_timeout=30,
        ) as websocket:

            print("COINBASE CONNECTED", flush=True)

            await self.subscribe_to_ticker(websocket, tags)
            print("COINBASE SUBSCRIPTION SENT", tags, flush=True)

            while True:
                try:
                    message = await asyncio.wait_for(
                        websocket.recv(),
                        timeout=15
                    )
                except asyncio.TimeoutError:
                    print("COINBASE NO DATA FOR 15 SECONDS", flush=True)
                    continue
                except Exception as e:
                    print("COINBASE WEBSOCKET ERROR:", repr(e), flush=True)
                    raise

                print("COINBASE RAW:", message, flush=True)

                try:
                    await self.process_message(message)
                except Exception:
                    traceback.print_exc()