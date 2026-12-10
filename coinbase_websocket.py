import asyncio
import threading
import json
from tkinter import messagebox
import websockets

COINBASE_WS_URL = "wss://ws-feed.exchange.coinbase.com"

class CoinbaseWebSocket:
    def __init__(self, root, series_tickers):
        self.root = root
        self.market_tickers = {series_ticker: {} for series_ticker in series_tickers}
        self.ws_url = COINBASE_WS_URL
        self.series_tickers = series_tickers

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

    async def process_message(self, message):
        """Process incoming WebSocket messages"""
        data = json.loads(message)
        msg_type = data.get("type")

        if msg_type == "ticker":
            product_id = data["product_id"]
            series = product_id.split("-", 1)[0]
            series_ticker = f'KX{series}15M'
            self.market_tickers[series_ticker] = data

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

        async with websockets.connect(ws_url) as websocket:
            await self.subscribe_to_ticker(websocket, tags)
            
            async for message in websocket:
                await self.process_message(message)

