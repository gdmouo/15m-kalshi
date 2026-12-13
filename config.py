from pathlib import Path
import sys
import datetime as dt
from dataclasses import dataclass

@dataclass
class ExecutionLoopParams:
    kelly_fraction: str
    minimum_balance: str
    maximum_balance: str
    estimation_method: str
    market_wait_time: str
    edge_minimum: str
    machine_interval: str
    tp: str
    sl: str
    extension_a: bool
    extension_b: bool
    extension_c: bool
    extension_d: bool
    extension_e: bool
    extension_f: bool
    extension_g: bool
    extension_h: bool
    time_in_force: str
    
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

MACHINE_A_ORDER_HISTORY_FILE = project_dir / "files/.machine_a_order_history.json"
MACHINE_B_ORDER_HISTORY_FILE = project_dir / "files/.machine_b_order_history.json"
MACHINE_C_ORDER_HISTORY_FILE = project_dir / "files/.machine_c_order_history.json"
MACHINE_D_ORDER_HISTORY_FILE = project_dir / "files/.machine_d_order_history.json"

BRIAR_FILE = project_dir / "files/.briar_file.json"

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

DEMO = "Demo"
PRODUCTION = "Production"

LOGONORMAL = "Lognormal"
EMPIRICAL = "Empirical"
ABLITERATION_T = "ABLITERATION_T"
MIX = "MIX"
CHAT_GPT_T = "CHATGPT_T"
WHATEVERTHISIS = "WHATEVERTHISIS"
#LOG_EMP = "Log BUY Emp SELL"

BTC_S_TICKER = "KXBTC15M"
ETH_S_TICKER = "KXETH15M"
SOL_S_TICKER = "KXSOL15M"
XRP_S_TICKER = "KXXRP15M"

SERIES_TICKERS = [BTC_S_TICKER, ETH_S_TICKER, SOL_S_TICKER, XRP_S_TICKER]

INTEND_BUY = "buy"
INTEND_SELL = "sell"
SIDE_UP = "up"
SIDE_DOWN = "down"

FULL_KELLY = "Full (100%)"
HALF_KELLY = "Half (50%)"
QUARTER_KELLY = "Quarter (25%)"

def utc_datetime(value):
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(str(value).replace('Z', '+00:00')).astimezone(dt.timezone.utc)
    except (TypeError, ValueError):
        return None
