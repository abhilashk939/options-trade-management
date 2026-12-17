import sys
import time
from loguru import logger

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from config import (
    PAPER_TRADING, DATA_DIR, ANGEL_API_KEY, ANGEL_CLIENT_CODE, ANGEL_PIN, ANGEL_TOTP_SECRET
)
from core.auth import SmartApiAuth
from core.order_engine import OrderExecutionEngine
from core.risk_manager import RiskManager

def emergency_stop_and_exit():
    print("=" * 70)
    print("      EMERGENCY SQUARE-OFF & ALGO KILL-SWITCH ACTIVATED        ")
    print("=" * 70)

    if PAPER_TRADING:
        logger.info("Bot is in PAPER TRADING mode. Squaring off paper ledger...")
        risk = RiskManager()
        engine = OrderExecutionEngine(auth=None, risk_manager=risk, is_paper=True)
        closed = engine.close_positions_by_sl()
        logger.success("All open paper positions squared off: {} position(s).", len(closed))
    else:
        logger.warning("Bot is in LIVE TRADING mode! Initiating broker square-off...")
        auth = SmartApiAuth(ANGEL_API_KEY, ANGEL_CLIENT_CODE, ANGEL_PIN, ANGEL_TOTP_SECRET)
        if not auth.login():
            logger.critical("Failed to authenticate with Angel One during emergency stop!")
            return

        client = auth.get_client()

        # 1. Cancel all pending orders (e.g., pending Stop-Loss orders)
        PENDING_STATUSES = {
            "open",
            "trigger pending",
            "validation pending",
            "open pending",
            "modify pending",
            "after market order req received",
        }
        try:
            ob = client.orderBook()
            orders = ob.get("data") or []
            pending_orders = [
                o for o in orders
                if (o.get("status") or "").strip().lower() in PENDING_STATUSES
            ]
            logger.info("Found {} pending orders to cancel.", len(pending_orders))
            cancel_failures = 0
            for o in pending_orders:
                try:
                    # Note: cancelOrder signature in smartapi-python is (order_id, variety)
                    client.cancelOrder(o.get("orderid"), o.get("variety", "NORMAL"))
                    logger.warning("Cancelled pending order: {} ({})", o.get("orderid"), o.get("tradingsymbol"))
                except Exception as ex:
                    cancel_failures += 1
                    logger.error("Failed to cancel order {}: {}", o.get("orderid"), ex)
            if cancel_failures > 0:
                logger.critical("WARNING: {} pending orders failed to cancel! Verify Angel One app immediately!", cancel_failures)
            if pending_orders:
                time.sleep(0.5)  # Allow Angel One RMS to release margins/locks from cancelled SL orders
        except Exception as e:
            logger.error("Error checking order book: {}", e)

        # 2. Square off all active open positions
        squareoff_failures = 0
        try:
            pos_res = client.position()
            positions = pos_res.get("data") or []
            open_positions = [p for p in positions if int(p.get("netqty", 0)) != 0]
            logger.info("Found {} open positions to square off.", len(open_positions))

            for p in open_positions:
                net_qty = int(p.get("netqty", 0))
                symbol = p.get("tradingsymbol")
                token = p.get("symboltoken")
                exchange = p.get("exchange", "NFO")
                prod_type = p.get("producttype", "INTRADAY")
                exit_action = "SELL" if net_qty > 0 else "BUY"

                exit_params = {
                    "variety": "NORMAL",
                    "tradingsymbol": symbol,
                    "symboltoken": str(token),
                    "transactiontype": exit_action,
                    "exchange": exchange,
                    "ordertype": "MARKET",
                    "producttype": prod_type,
                    "duration": "DAY",
                    "price": "0",
                    "quantity": str(abs(net_qty))
                }

                logger.warning("Squaring off: {} x {} @ MARKET", exit_action, symbol)
                res = client.placeOrder(exit_params)
                ok = (isinstance(res, str) and bool(res.strip())) or (isinstance(res, dict) and bool(res.get("status")))
                if ok:
                    logger.success("Square-off order placed: {}", res)
                else:
                    squareoff_failures += 1
                    logger.critical("FAILED to square off {}! Broker response: {}", symbol, res)
        except Exception as e:
            squareoff_failures += 1
            logger.error("Error squaring off positions: {}", e)

        if cancel_failures == 0 and squareoff_failures == 0:
            live_pos_file = DATA_DIR / "live_positions.json"
            try:
                live_pos_file.write_text("{}", encoding="utf-8")
                logger.info("Cleared local live_positions.json state after clean emergency square-off.")
            except Exception as e:
                logger.error("Failed to clear live_positions.json: {}", e)

    print("\n" + "=" * 70)
    print("All pending orders cancelled and open positions squared off.")
    print("=" * 70)

if __name__ == "__main__":
    emergency_stop_and_exit()
