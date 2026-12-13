import asyncio
import threading
import base64
import json
import time
import traceback
from tkinter import messagebox
import websockets
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

WS_PROD_URL = "wss://external-api-ws.kalshi.com/trade-api/ws/v2"
WS_DEMO_URL = "wss://external-api-ws.demo.kalshi.co/trade-api/ws/v2"

def sign_text(private_key, text: str) -> str:
    """Sign message with the key's algorithm: Ed25519, or RSA-PSS for RSA keys"""
    message = text.encode('utf-8')
    if isinstance(private_key, Ed25519PrivateKey):
        signature = private_key.sign(message)
    else:
        signature = private_key.sign(
            message,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.DIGEST_LENGTH
            ),
            hashes.SHA256()
        )
    return base64.b64encode(signature).decode('utf-8')

def create_headers(key_id, private_key, method: str, path: str) -> dict:
    """Create authentication headers"""
    timestamp = str(int(time.time() * 1000))
    msg_string = timestamp + method + path.split('?')[0]
    signature = sign_text(private_key, msg_string)

    return {
        "Content-Type": "application/json",
        "KALSHI-ACCESS-KEY": key_id,
        "KALSHI-ACCESS-SIGNATURE": signature,
        "KALSHI-ACCESS-TIMESTAMP": timestamp,
    }

class KalshiWebSocket:
    def __init__(self, root, series_tickers, key_id, private_key_path, env):
        if not key_id or not private_key_path or not env:
            raise ValueError("Sign in details not provided.")
        self.root = root
        self.crypto_benchmarks = {series_ticker: {} for series_ticker in series_tickers}
        self.market_tickers = {series_ticker: {} for series_ticker in series_tickers}
        self.key_id = key_id
        self.private_key_path = private_key_path
        self.ws_url = WS_PROD_URL if env == "Production" else WS_DEMO_URL
        self.series_tickers = series_tickers

        stream = threading.Thread(target=self.stream_market, daemon=True)
        stream.start()

    def stream_market(self):
        try:
            asyncio.run(self.connect())
        except Exception as exc:
            self.root.after(0, lambda e=str(exc): (messagebox.showinfo('error:',e)))

    async def subscribe_to_ticker(self, websocket):
        """Subscribe to ticker updates"""
        subscription = {
            "id": 1,
            "cmd": "subscribe",
            "params": {
                "channels": ["ticker"]
            }
        }
        await websocket.send(json.dumps(subscription))

    async def subscribe_to_benchmarks(self, websocket, index_ids):
        subscription = {
            "id": 1,
            "cmd": "subscribe",
            "params": {
                "channels": ["cfbenchmarks_value"],
                "index_ids": index_ids
            }
        }
        await websocket.send(json.dumps(subscription))

    async def subscribe_to_benchmarks(self, websocket, index_ids):
        subscription = {
            "id": 1,
            "cmd": "subscribe",
            "params": {
                "channels": ["cfbenchmarks_value"],
                "index_ids": index_ids
            }
        }
        await websocket.send(json.dumps(subscription))

    async def process_message(self, message):
        """Process incoming WebSocket messages"""
        data = json.loads(message)
        msg_type = data.get("type")

        if msg_type == "ticker":
            market = data["msg"]["market_ticker"]
            series = market.split("-", 1)[0]
            self.market_tickers[series] = data["msg"]

        elif msg_type == "cfbenchmarks_value":
            index = data['msg']['index_id']
            match index:
                case "BRTI":
                    self.crypto_benchmarks["KXBTC15M"] = data['msg']
                case "ETHUSD_RTI":
                    self.crypto_benchmarks["KXETH15M"] = data['msg']
                case "SOLUSD_RTI":
                    self.crypto_benchmarks["KXSOL15M"] = data['msg']
                case "XRPUSD_RTI":
                    self.crypto_benchmarks["KXXRP15M"] = data['msg']

        elif msg_type == "error":
            error_code = data.get("msg", {}).get("code")
            error_msg = data.get("msg", {}).get("msg")
            print(f"Error {error_code}: {error_msg}")

    async def connect(self):
        key_id = self.key_id
        private_key_path = self.private_key_path
        ws_url = self.ws_url

        with open(private_key_path, 'rb') as f:
            private_key = serialization.load_pem_private_key(
                f.read(),
                password=None
            )
        ws_headers = create_headers(key_id, private_key, "GET", "/trade-api/ws/v2")

        indices = []

        for series_ticker in self.series_tickers:
            match series_ticker:
                case "KXBTC15M":
                    indices.append("BRTI")
                case "KXETH15M":
                    indices.append("ETHUSD_RTI")
                case "KXSOL15M":
                    indices.append("SOLUSD_RTI")
                case "KXXRP15M":
                    indices.append("XRPUSD_RTI")

        async with websockets.connect(
            ws_url,
            additional_headers=ws_headers,
            ping_interval=20,
            ping_timeout=30,
        ) as websocket:

            print("CONNECTED", flush=True)

            await self.subscribe_to_ticker(websocket)
            print("TICKER SUBSCRIPTION SENT", flush=True)

            await self.subscribe_to_benchmarks(websocket, indices)
            print("BENCHMARK SUBSCRIPTION SENT", indices, flush=True)

            while True:
                try:
                    message = await asyncio.wait_for(
                        websocket.recv(),
                        timeout=15
                    )
                except asyncio.TimeoutError:
                    print("NO DATA FOR 15 SECONDS", flush=True)
                    continue
                except Exception as e:
                    print("WEBSOCKET ERROR:", repr(e), flush=True)
                    raise

                print("RAW:", message, flush=True)

                try:
                    await self.process_message(message)
                except Exception:
                    traceback.print_exc()

