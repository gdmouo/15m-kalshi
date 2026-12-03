
from pathlib import Path
import sys
import datetime as dt

from kalshi_api import (
    API
)

DEMO_URL = 'https://external-api.demo.kalshi.co/trade-api/v2'
PRODUCTION_URL = 'https://external-api.kalshi.com/trade-api/v2'
COINBASE_URL = 'https://api.exchange.coinbase.com'

KELLY_FRACTION = 0.25
DEFAULT_FEE_CENTS = '0.0'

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
    'DOGE': {'name': 'DOGE', 'product': 'DOGE-USD'},
    'ZEC': {'name': 'ZEC', 'product': 'ZEC-USD'},
    'NEAR': {'name': 'NEAR', 'product': 'NEAR-USD'},
    'HYPE': {'name': 'HYPE', 'product': 'HYPE-USD'},
}

class ExecutionLoopParams:
    ticker: str
    multiplier: float
    tp: float
    sl: float
    api: API
    bal_min: float
    bal_max: float
    estimation_method: str
    starting_intent: str
    market_wait_time: float
    edge_minimum: float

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
