import sys
import threading
import time
import webbrowser
import uvicorn

from config import WEB_HOST, WEB_PORT, PAPER_TRADING, REAL_DATA_PAPER_TRADING
from main import setup_logger
from web.server import create_app


def _open_browser_when_ready(url: str):
    time.sleep(1.2)
    try:
        webbrowser.open(url)
    except Exception:
        pass


if __name__ == "__main__":
    setup_logger()
    url = f"http://{WEB_HOST}:{WEB_PORT}"
    print("=" * 68)
    print("  Angel One Algo Trading Desk — Local Web Dashboard")
    print(f"  URL             : {url}")
    print(f"  Active Mode     : {'PAPER TRADING (Safe)' if PAPER_TRADING else 'LIVE TRADING'}")
    print(f"  Real-Data Feed  : {'ENABLED (Live Quotes + Slippage)' if REAL_DATA_PAPER_TRADING else 'DISABLED'}")
    print("=" * 68)
    if "--no-browser" not in sys.argv:
        threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()
    uvicorn.run(create_app(), host=WEB_HOST, port=WEB_PORT, log_level="info")
