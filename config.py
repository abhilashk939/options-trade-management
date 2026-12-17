import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# Load .env file
load_dotenv(BASE_DIR / ".env")

# SmartAPI Credentials
ANGEL_API_KEY = os.getenv("ANGEL_API_KEY", "")
ANGEL_CLIENT_CODE = os.getenv("ANGEL_CLIENT_CODE", "")
ANGEL_PIN = os.getenv("ANGEL_PIN", "")
ANGEL_TOTP_SECRET = os.getenv("ANGEL_TOTP_SECRET", "")

# Telegram User Client Credentials
TELEGRAM_API_ID = int(os.getenv("TELEGRAM_API_ID", "0"))
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "")
TELEGRAM_PHONE = os.getenv("TELEGRAM_PHONE", "")

# Parse target channels into list of integers or strings
_channels_raw = os.getenv("TELEGRAM_TARGET_CHANNELS", "")
TELEGRAM_TARGET_CHANNELS = []
if _channels_raw:
    for ch in _channels_raw.split(","):
        ch = ch.strip()
        if ch:
            if ch.startswith("-") and ch[1:].isdigit():
                TELEGRAM_TARGET_CHANNELS.append(int(ch))
            elif ch.isdigit():
                TELEGRAM_TARGET_CHANNELS.append(int(ch))
            else:
                TELEGRAM_TARGET_CHANNELS.append(ch)

# Trading & Risk Controls
PAPER_TRADING = os.getenv("PAPER_TRADING", "True").strip().lower() in ("true", "1", "yes")
REAL_DATA_PAPER_TRADING = os.getenv("REAL_DATA_PAPER_TRADING", "True").strip().lower() in ("true", "1", "yes")
PAPER_SLIPPAGE_ENABLED = os.getenv("PAPER_SLIPPAGE_ENABLED", "True").strip().lower() in ("true", "1", "yes")
PAPER_TICK_POLL_SEC = float(os.getenv("PAPER_TICK_POLL_SEC", "1.5"))
LIMIT_ORDER_TIMEOUT_SEC = float(os.getenv("LIMIT_ORDER_TIMEOUT_SEC", "300.0"))
SCENARIOS_PAPER_MODE = os.getenv("SCENARIOS_PAPER_MODE", "False").strip().lower() in ("true", "1", "yes")
SPREAD_MODE_ENABLED = os.getenv("SPREAD_MODE_ENABLED", "False").strip().lower() in ("true", "1", "yes")
SPREAD_LOTS = int(os.getenv("SPREAD_LOTS", "1"))
SPREAD_NIFTY_WIDTH = int(os.getenv("SPREAD_NIFTY_WIDTH", "200"))
SPREAD_SENSEX_WIDTH = int(os.getenv("SPREAD_SENSEX_WIDTH", "500"))
SPREAD_TP_PCT = float(os.getenv("SPREAD_TP_PCT", "0.55"))
SPREAD_SL_PCT = float(os.getenv("SPREAD_SL_PCT", "1.00"))
STRATEGY_MODE = os.getenv("STRATEGY_MODE", "GOLD_STANDARD").strip().upper()
MAX_DAILY_LOSS = float(os.getenv("MAX_DAILY_LOSS", "7000.0"))
MAX_CONSECUTIVE_LOSSES = int(os.getenv("MAX_CONSECUTIVE_LOSSES", "2"))
MAX_LOTS_PER_TRADE = int(os.getenv("MAX_LOTS_PER_TRADE", "5"))

# Local Dashboard Settings
WEB_HOST = os.getenv("WEB_HOST", "127.0.0.1").strip()
WEB_PORT = int(os.getenv("WEB_PORT", "8000"))

# Crypto Photo-Signal Channel & Paper Trading Settings
_crypto_ch_raw = os.getenv("CRYPTO_TARGET_CHANNELS", "")
CRYPTO_TARGET_CHANNELS = []
if _crypto_ch_raw:
    for ch in _crypto_ch_raw.split(","):
        ch = ch.strip()
        if ch:
            if ch.startswith("-") and ch[1:].isdigit():
                CRYPTO_TARGET_CHANNELS.append(int(ch))
            elif ch.isdigit():
                CRYPTO_TARGET_CHANNELS.append(int(ch))
            else:
                CRYPTO_TARGET_CHANNELS.append(ch)

CRYPTO_PAPER_TRADING = os.getenv("CRYPTO_PAPER_TRADING", "True").strip().lower() in ("true", "1", "yes")
CRYPTO_EXCHANGE = os.getenv("CRYPTO_EXCHANGE", "bybit").strip().lower()
CRYPTO_POSITION_USD = float(os.getenv("CRYPTO_POSITION_USD", "250.0"))
CRYPTO_TP1_EXIT_PCT = float(os.getenv("CRYPTO_TP1_EXIT_PCT", "0.5"))
CRYPTO_TAKER_FEE_PCT = float(os.getenv("CRYPTO_TAKER_FEE_PCT", "0.00055"))
USD_INR_RATE = float(os.getenv("USD_INR_RATE", "84.5"))

# Vision AI Settings (for reading Crypto Trade Photos)
CRYPTO_VISION_PROVIDER = os.getenv("CRYPTO_VISION_PROVIDER", "auto").strip().lower()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_VISION_MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4o-mini").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_VISION_MODEL = os.getenv("GEMINI_VISION_MODEL", "gemini-3-flash-preview").strip()
CRYPTO_IMAGES_DIR = DATA_DIR / "crypto_signals"
CRYPTO_IMAGES_DIR.mkdir(exist_ok=True)

# Gold Standard Dynamic Sizing Parameters
NIFTY_STANDARD_LOTS = int(os.getenv("NIFTY_STANDARD_LOTS", "3"))
SENSEX_STANDARD_LOTS = int(os.getenv("SENSEX_STANDARD_LOTS", "5"))
NIFTY_TP1_EXIT_LOTS = int(os.getenv("NIFTY_TP1_EXIT_LOTS", "1"))
SENSEX_TP1_EXIT_LOTS = int(os.getenv("SENSEX_TP1_EXIT_LOTS", "2"))
BREAKOUT_NIFTY_LOTS = int(os.getenv("BREAKOUT_NIFTY_LOTS", "1"))
BREAKOUT_SENSEX_LOTS = int(os.getenv("BREAKOUT_SENSEX_LOTS", "2"))

DEFAULT_EXCHANGE = os.getenv("DEFAULT_EXCHANGE", "NFO").strip()
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Scrip Master Endpoint & Cache
SCRIP_MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
SCRIP_MASTER_FILE = DATA_DIR / "scrip_master.json"

# Supported Index Names
SUPPORTED_INDICES = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX", "BANKEX"}
