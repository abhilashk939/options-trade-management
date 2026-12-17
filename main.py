import sys
import os
import time
import re
import asyncio
import argparse
from typing import Optional, Dict, Any, List
from pathlib import Path

# Ensure UTF-8 encoding for console on Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from loguru import logger

from config import (
    BASE_DIR, LOG_LEVEL, PAPER_TRADING, REAL_DATA_PAPER_TRADING,
    PAPER_SLIPPAGE_ENABLED, PAPER_TICK_POLL_SEC, STRATEGY_MODE,
    SPREAD_MODE_ENABLED, SPREAD_LOTS, SPREAD_NIFTY_WIDTH, SPREAD_SENSEX_WIDTH,
    SCENARIOS_PAPER_MODE,
    WEB_HOST, WEB_PORT, CRYPTO_TARGET_CHANNELS,
    ANGEL_API_KEY, ANGEL_CLIENT_CODE, ANGEL_PIN, ANGEL_TOTP_SECRET,
    TELEGRAM_API_ID, TELEGRAM_API_HASH, TELEGRAM_PHONE, TELEGRAM_TARGET_CHANNELS
)
from core.auth import SmartApiAuth
from core.crypto_engine import CryptoPaperEngine
from core.crypto_vision import CryptoVisionExtractor
from core.market_data import MarketDataService
from core.scrip_master import ScripMaster
from core.parser import SignalParser, round_to_tick
from core.risk_manager import RiskManager
from core.order_engine import OrderExecutionEngine
from core.scenario_paper_engine import ScenarioPaperEngine
from listeners.telegram_client import TelegramListener


def setup_logger():
    """Configures console and file logging with rotation."""
    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)

    logger.remove()
    # Console formatting
    logger.add(
        sys.stdout,
        level=LOG_LEVEL,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{message}</cyan>"
    )
    # File logging
    logger.add(
        log_dir / "algo_{time:YYYY-MM-DD}.log",
        rotation="10 MB",
        retention="14 days",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}"
    )


def _extract_symbol_hint(text: str) -> Optional[str]:
    """Extracts structured symbol hint ('UNDERLYING|STRIKEOPT' or 'UNDERLYING') for real Angel One symbols."""
    idx = SignalParser.INDEX_PATTERN.search(text)
    cepe = SignalParser.STRIKE_CEPE_PATTERN.search(text)
    if idx and cepe:
        und = re.sub(r"\s+", "", idx.group(1).upper())
        if cepe.group(1) and cepe.group(2):
            return f"{und}|{int(float(cepe.group(1)))}{cepe.group(2).upper()}"
        elif cepe.group(3) and cepe.group(4):
            return f"{und}|{int(float(cepe.group(4)))}{cepe.group(3).upper()}"
    if idx:
        return re.sub(r"\s+", "", idx.group(1).upper())
    return None


LTP_REGEX = re.compile(rf"\b(?:Live\s*LTP|LTP)\s*[:=\-]?\s*{SignalParser.CURRENCY}(\d+(?:\.\d+)?)", re.IGNORECASE)
TICK_REGEX = re.compile(r"(?<!\+)(?:₹|Rs\.?)\s*(\d+(?:\.\d+)?)\s*(?:🔥|🚀|✅)", re.IGNORECASE)
PROFIT_HYPE_REGEX = re.compile(r"\b(?:profit|gain|gains|pts|points|booked|up\s+by)\b", re.IGNORECASE)


class TradingBotApp:
    """Central orchestrator wiring Telegram, Parser, Scrip Master, Risk, and Order Engine."""

    def __init__(self):
        self.scrip_master = ScripMaster()
        self.risk_manager = RiskManager()
        self.auth = SmartApiAuth(
            api_key=ANGEL_API_KEY,
            client_code=ANGEL_CLIENT_CODE,
            pin=ANGEL_PIN,
            totp_secret=ANGEL_TOTP_SECRET
        )
        self.market_data = MarketDataService(self.auth)
        self.order_engine = OrderExecutionEngine(
            auth=self.auth,
            risk_manager=self.risk_manager,
            is_paper=PAPER_TRADING
        )
        self.crypto_engine = CryptoPaperEngine()
        self.scenario_engine = ScenarioPaperEngine()
        self.pending_signal = None
        self.pending_time = 0
        self.pending_tp_sl = None
        self.pending_tp_sl_time = 0

    def initialize(self) -> bool:
        """Initializes broker connection, real-data market feed, and scrip master data."""
        mode_str = "[PAPER TRADING MODE]" if PAPER_TRADING else "[LIVE TRADING MODE]"
        logger.info("==================================================")
        logger.info("   Starting Angel One Telegram Trading Engine     ")
        logger.info("   Mode: {}                                       ", mode_str)
        logger.info("   Strategy: [{}]                                 ", STRATEGY_MODE)
        logger.info("==================================================")

        # 1. Load Scrip Master
        logger.info("Loading Angel One Scrip Master instruments...")
        if not self.scrip_master.load():
            logger.error("Failed to load Scrip Master. Unable to map contracts.")
            return False

        # 2. Broker Authentication & Real-Data Paper Feed Wiring
        if not PAPER_TRADING:
            logger.info("Live trading enabled. Authenticating with Angel One...")
            if not self.auth.login():
                logger.critical("Angel One login failed! Cannot proceed in LIVE mode.")
                return False
        else:
            self.order_engine.is_paper = True
            self.order_engine.attach_market_data(
                self.market_data,
                use_real_market_data=REAL_DATA_PAPER_TRADING,
                slippage_enabled=PAPER_SLIPPAGE_ENABLED,
            )
            self.scenario_engine.attach_market_data(
                self.market_data,
                use_real_market_data=REAL_DATA_PAPER_TRADING,
                slippage_enabled=PAPER_SLIPPAGE_ENABLED,
            )
            if SCENARIOS_PAPER_MODE:
                logger.info("ALL-SCENARIOS (S1 1L / S2 3L / S3 3L Trail / S4 10L Swing) PAPER MODE ENABLED! Logging to scenarios_paper_log.csv.")
            if REAL_DATA_PAPER_TRADING:
                logger.info("PAPER mode with REAL MARKET DATA enabled. Connecting read-only SmartAPI market feed...")
                if self.market_data.ensure_connected():
                    logger.success("Read-only Angel One live quote feed ACTIVE for realistic paper fills & tick SL/TP!")
                else:
                    logger.warning("Read-only SmartAPI quote feed unavailable right now; Paper Engine will fall back cleanly until session reconnects.")
            else:
                logger.info("Running in deterministic PAPER mode. Real broker login bypassed for safety.")

        return True

    def process_incoming_tip(self, text: str):
        """Processes a raw signal message end-to-end, supporting 2-part messages and live channel updates."""
        logger.info("--------------------------------------------------")
        logger.info("Processing Message: {}", text.replace('\n', ' '))

        sym_hint = _extract_symbol_hint(text)

        # 1. Check if this is a Channel Stop Loss / Position Closed / Cancelled notice
        if re.search(r"STOP\s*LOSS\s*HIT|\bSL\s*HIT\b|Position\s*closed", text, re.IGNORECASE):
            ltp_match = LTP_REGEX.search(text)
            exit_price = float(ltp_match.group(1)) if ltp_match else None
            logger.info("Channel Stop Loss notification detected. Closing active positions...")
            self.order_engine.close_positions_by_sl(exit_price=exit_price, symbol=sym_hint)
            if SCENARIOS_PAPER_MODE and PAPER_TRADING:
                self.scenario_engine.cancel_pending_on_channel_sl(symbol=sym_hint)
            return
        if re.search(r"Entry\s+(?:yet\s+no|not)\s+triggered|Trade\s+Cancelled", text, re.IGNORECASE):
            logger.info("Channel cancelled/untriggered notice detected.")
            if SCENARIOS_PAPER_MODE and PAPER_TRADING:
                self.scenario_engine.cancel_pending_on_channel_sl(symbol=sym_hint)
            return

        # 2. Check if this is a Target Done or LTP Price Update
        target_match = re.search(r"(?:Target|Tgt|TP)\s*(\d)\s*(?:done|achieved|hit)", text, re.IGNORECASE)
        ltp_match = LTP_REGEX.search(text)
        tick_match = None if PROFIT_HYPE_REGEX.search(text) else TICK_REGEX.search(text)

        ltp_price = float(ltp_match.group(1)) if ltp_match else None
        current_tick = ltp_price if ltp_price is not None else (float(tick_match.group(1)) if tick_match else None)

        if target_match:
            t_num = int(target_match.group(1))
            logger.info("Channel Target {} completed!", t_num)
            if t_num == 1:
                logger.info("🎯 Target 1 confirmed! Moving SL to Entry Price (Break-Even)...")
                self.order_engine.trail_sl_to_entry(symbol=sym_hint)
            elif t_num == 3:
                logger.info("🚀 Target 3 confirmed! Exiting positions immediately at TP3...")
                self.order_engine.exit_at_tp3(exit_price=ltp_price, symbol=sym_hint)

            if ltp_price is not None:
                self.order_engine.update_price(ltp_price, symbol=sym_hint)
                logger.info("Channel Target {} completed @ {:.2f}", target_match.group(1), ltp_price)
            return  # Bug 17: Always stop here, never fall through into Part 2 SL buffering!

        # Extract potential SL and TPs from this message (using robust parser, Bug 16, V2-06)
        sl_match = SignalParser.SL_PATTERN.search(text)
        tp_matches = SignalParser.parse_targets(text)

        has_contract_ref = bool(
            SignalParser.INDEX_PATTERN.search(text) or SignalParser.STRIKE_CEPE_PATTERN.search(text)
        )

        # Bug 18: Only treat as pure tick update if NOT a full entry-like signal
        is_entry_like = bool(
            SignalParser.INDEX_PATTERN.search(text)
            and SignalParser.STRIKE_CEPE_PATTERN.search(text)
            and (re.search(r"\b(BUY|SELL)\b", text, re.IGNORECASE) or sl_match or tp_matches)
        )
        if current_tick and not is_entry_like:
            self.order_engine.update_price(current_tick, symbol=sym_hint)
            return

        # Case A: Part 1 arrived earlier, and this message is Part 2 (NO contract reference!)
        if self.pending_signal and (time.time() - self.pending_time) < 30:
            if sl_match and not has_contract_ref:
                sl_val = round_to_tick(float(sl_match.group(1)))
                self.pending_signal.stop_loss = sl_val
                if tp_matches:
                    self.pending_signal.targets = tp_matches
                if SignalParser.SETUP_PATTERN.search(text):
                    self.pending_signal.setup = SignalParser.parse_setup(text)
                logger.success(
                    "Part 2 received! Completed Signal: {} {} Strike {} {} | Setup: {} | Entry: {} | SL: {} | Targets: {}",
                    self.pending_signal.action, self.pending_signal.underlying,
                    self.pending_signal.strike, self.pending_signal.option_type,
                    self.pending_signal.setup, self.pending_signal.entry_price,
                    self.pending_signal.stop_loss, self.pending_signal.targets
                )
                signal_to_execute = self.pending_signal
                self.pending_signal = None
                # Bug 15: Validate partial signal before execution
                is_valid, val_err = SignalParser._validate(signal_to_execute)
                if not is_valid:
                    logger.warning("Combined Part 1 + Part 2 signal validation failed: {}", val_err)
                    return
                self._execute_signal(signal_to_execute)
                return

        # 1. Parse Signal
        signal = SignalParser.parse(text)
        if not signal.is_valid:
            # Buffer ONLY standalone SL/TP messages (never invalid full entry messages!)
            if sl_match and not has_contract_ref:
                sl_val = round_to_tick(float(sl_match.group(1)))
                targets = tp_matches
                setup_in_part2 = SignalParser.parse_setup(text) if SignalParser.SETUP_PATTERN.search(text) else None
                self.pending_tp_sl = {"sl": sl_val, "targets": targets, "setup": setup_in_part2}
                self.pending_tp_sl_time = time.time()
                logger.info("Buffered standalone TP/SL message (waiting for Entry message within 15s): SL={}, Targets={}, Setup={}", sl_val, targets, setup_in_part2)
                return
            logger.warning("Message ignored: {}", signal.error_message)
            return

        # Case B: Part 1 arrived, check if Part 2 was already received slightly ahead of time
        if signal.stop_loss is None:
            if self.pending_tp_sl and (time.time() - self.pending_tp_sl_time) < 15:
                signal.stop_loss = self.pending_tp_sl["sl"]
                signal.targets = self.pending_tp_sl["targets"]
                if self.pending_tp_sl.get("setup"):
                    signal.setup = self.pending_tp_sl["setup"]
                logger.success(
                    "Matched with pre-buffered Part 2! Completed Signal: {} {} Strike {} {} | Setup: {} | Entry: {} | SL: {} | Targets: {}",
                    signal.action, signal.underlying, signal.strike, signal.option_type,
                    signal.setup, signal.entry_price, signal.stop_loss, signal.targets
                )
                self.pending_tp_sl = None
                # Bug 15: Validate partial signal before execution
                is_valid, val_err = SignalParser._validate(signal)
                if not is_valid:
                    logger.warning("Combined Part 2 + Part 1 signal validation failed: {}", val_err)
                    return
                self._execute_signal(signal)
                return

            # Otherwise hold as pending Part 1 (waiting up to 30s)
            logger.info("Part 1 detected (Waiting up to 30s for Stop-Loss message): {} {} Strike {} {}",
                        signal.action, signal.underlying, signal.strike, signal.option_type)
            self.pending_signal = signal
            self.pending_time = time.time()
            return

        # Clear any stale pending_signal once a new complete signal arrives
        self.pending_signal = None
        # Complete signal with SL present, execute immediately
        self._execute_signal(signal)

    def _execute_signal(self, signal):
        """Resolves contract and executes order."""
        # 1. Resolve Contract in Scrip Master
        contract = self.scrip_master.find_option_contract(
            underlying=signal.underlying,
            strike=signal.strike,
            option_type=signal.option_type
        )
        if not contract:
            logger.error(
                "Contract resolution failed for {} Strike {} {}",
                signal.underlying, signal.strike, signal.option_type
            )
            return

        lot_size = int(contract.get("lotsize", 1))

        # 2. All-Scenarios Multi-Strategy Paper Mode (Logs S1, S2, S3, S4 concurrently)
        if SCENARIOS_PAPER_MODE and PAPER_TRADING:
            gs_ok, gs_reason, _, _ = self.risk_manager.evaluate_gold_standard_order(signal=signal, lot_size=lot_size)
            res = self.scenario_engine.execute_all_scenarios(
                signal=signal,
                instrument=contract,
                gs_allowed=gs_ok,
                gs_reason=gs_reason,
            )
            logger.info("All-Scenarios Paper Execution Result: {}", res)
            logger.info("--------------------------------------------------")
            return

        # 2b. Evaluate Risk & Size Order
        if STRATEGY_MODE == "GOLD_STANDARD":
            allowed, reason, quantity, exit1_quantity = self.risk_manager.evaluate_gold_standard_order(
                signal=signal,
                lot_size=lot_size
            )
        else:
            allowed, reason, quantity = self.risk_manager.evaluate_order(
                signal=signal,
                lot_size=lot_size
            )
            exit1_quantity = 0

        if not allowed:
            logger.warning("Order skipped/blocked by Risk Manager: {}", reason)
            return

        logger.info("Risk checks passed: {} (Total Qty: {}, TP1 Exit Qty: {})", reason, quantity, exit1_quantity)

        # 3. Execute Order (Credit Spread Paper Simulation OR Standard Single-Leg)
        if SPREAD_MODE_ENABLED and PAPER_TRADING:
            und_u = (signal.underlying or "").upper()
            width = SPREAD_SENSEX_WIDTH if und_u == "SENSEX" else SPREAD_NIFTY_WIDTH
            if signal.option_type.upper() == "CE":
                short_type = "PE"
                hedge_strike = signal.strike - width
            else:
                short_type = "CE"
                hedge_strike = signal.strike + width
            short_contract = self.scrip_master.find_option_contract(
                underlying=signal.underlying, strike=signal.strike, option_type=short_type
            )
            exp_val = short_contract.get("expiry") if short_contract else None
            hedge_contract = (
                (
                    self.scrip_master.find_option_contract(
                        underlying=signal.underlying,
                        strike=hedge_strike,
                        option_type=short_type,
                        expiry=exp_val,
                    )
                    if exp_val
                    else self.scrip_master.find_option_contract(
                        underlying=signal.underlying,
                        strike=hedge_strike,
                        option_type=short_type,
                    )
                )
                if short_contract
                else None
            )
            if not short_contract or not hedge_contract:
                logger.error("Credit Spread contract resolution failed for {} {} (short {}, hedge {})",
                             signal.underlying, short_type, signal.strike, hedge_strike)
                return
            spread_qty = SPREAD_LOTS * int(short_contract.get("lotsize", lot_size))
            result = self.order_engine.execute_credit_spread(signal, short_contract, hedge_contract, spread_qty)
            logger.info("Credit Spread Execution Result: {}", result)
            logger.info("--------------------------------------------------")
            return

        result = self.order_engine.execute(signal, contract, quantity, exit1_quantity=exit1_quantity)
        logger.info("Execution Result: {}", result)
        logger.info("--------------------------------------------------")

    def process_crypto_photo(self, image_bytes: bytes, caption: str = "", image_filename: Optional[str] = None):
        """Extracts a crypto trade signal from a Telegram photo via Vision AI and executes in CryptoPaperEngine."""
        logger.info("--------------------------------------------------")
        logger.info("Processing Crypto Photo Signal ({})...", image_filename or "image")
        sig = CryptoVisionExtractor.extract_from_image(image_bytes, caption=caption, image_filename=image_filename)
        if not sig.is_valid:
            logger.warning("Crypto photo ignored: {}", sig.error_message)
            return None
        res = self.crypto_engine.execute_signal(sig)
        logger.info("Crypto Paper Execution Result: {}", res)
        return res

    def run_telegram_listener(self):
        """Starts the Telegram listener event loop with live quote/position reconciliation."""
        def _combined_reconcile():
            if not PAPER_TRADING:
                self.order_engine.reconcile_live_positions()
            elif REAL_DATA_PAPER_TRADING:
                if SCENARIOS_PAPER_MODE:
                    if self.scenario_engine.active_positions:
                        self.scenario_engine.poll_live_ticks()
                else:
                    self.order_engine.poll_live_ticks_for_paper()
            if self.crypto_engine.active_positions:
                self.crypto_engine.poll_all_open_positions()

        reconcile_sec = 10.0 if not PAPER_TRADING else PAPER_TICK_POLL_SEC

        listener = TelegramListener(
            api_id=TELEGRAM_API_ID,
            api_hash=TELEGRAM_API_HASH,
            phone=TELEGRAM_PHONE,
            target_channels=TELEGRAM_TARGET_CHANNELS,
            on_message_callback=self.process_incoming_tip,
            on_reconcile_callback=_combined_reconcile,
            reconcile_interval_sec=reconcile_sec,
            crypto_channels=CRYPTO_TARGET_CHANNELS,
            on_crypto_photo_callback=self.process_crypto_photo,
        )
        while True:
            try:
                asyncio.run(listener.start())
            except KeyboardInterrupt:
                logger.info("Bot execution halted by user.")
                break
            except Exception as e:
                logger.warning("Telegram listener event loop ended: {}. Auto-reconnecting in 5s...", e)
                time.sleep(5)


def main():
    setup_logger()

    parser = argparse.ArgumentParser(description="Angel One Telegram Algo Trading Engine")
    parser.add_argument(
        "--test-tip",
        type=str,
        help="Simulate a single tip message directly without connecting to Telegram"
    )
    parser.add_argument(
        "--pnl",
        action="store_true",
        help="Display trading ledger and PnL performance summary"
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="Launch the local Paper & Real Trading Web Dashboard"
    )
    args = parser.parse_args()

    if args.web:
        import uvicorn
        from web.server import create_app
        logger.info("Starting local dashboard at http://{}:{}", WEB_HOST, WEB_PORT)
        uvicorn.run(create_app(), host=WEB_HOST, port=WEB_PORT, log_level="info")
        return

    app = TradingBotApp()
    if not app.initialize():
        sys.exit(1)

    if args.pnl:
        summary = app.order_engine.get_ledger_summary()
        mode_lbl = "PAPER TRADING" if PAPER_TRADING else "LIVE TRADING"
        print("\n" + "=" * 70)
        print(f"       {mode_lbl} PERFORMANCE & PnL SUMMARY       ")
        print("=" * 70)
        print(f"Total Trades Taken : {summary.get('total_trades', 0)}")
        print(f"Closed Trades      : {summary.get('closed_trades', 0)}")
        print(f"Open Positions     : {summary.get('open_positions', 0)}")
        print(f"Wins / Losses      : {summary.get('wins', 0)}W / {summary.get('losses', 0)}L (Win Rate: {summary.get('win_rate', 0.0)}%)")
        gross_val = summary.get('gross_pnl', summary.get('total_pnl', 0.0))
        net_val = summary.get('net_pnl', gross_val)
        charges_val = summary.get('total_charges', 0.0)
        print(f"Gross Realized PnL : ₹{gross_val:+,.2f}")
        print(f"Brokerage & Taxes  : ₹{charges_val:,.2f}")
        print(f"Net PnL (w/ Slip)  : ₹{net_val:+,.2f}")
        print("-" * 70)
        print("TRADE LEDGER:")
        for t in summary.get("ledger", []):
            net_t_pnl = float(t.get("net_pnl") if t.get("net_pnl") is not None else (float(t.get("pnl", 0.0)) + float(t.get("realized_tp1_pnl", 0.0))))
            pnl_str = f"₹{net_t_pnl:+,.2f} net" if t.get("status") == "CLOSED" else f"OPEN (TP1: ₹{t.get('realized_tp1_pnl', 0):+,.2f})"
            exit_info = f"Exit: ₹{t.get('exit_price')} (slip {t.get('exit_slippage', 0):+.2f}, {t.get('exit_reason')})" if t.get("status") == "CLOSED" else "Status: OPEN"
            print(f"  [{t.get('timestamp')}] {t.get('symbol')} x {t.get('initial_quantity', t.get('quantity'))} @ ₹{t.get('fill_price')} (slip {t.get('entry_slippage', 0):+.2f}) | {exit_info} | {pnl_str}")
        print("=" * 70 + "\n")
        return

    try:
        if args.test_tip:
            logger.info("Simulating test tip from CLI...")
            app.process_incoming_tip(args.test_tip)
        else:
            logger.info("Launching live Telegram listener...")
            app.run_telegram_listener()
    except KeyboardInterrupt:
        logger.info("Shutdown requested (Ctrl+C). Bot stopped cleanly.")
    except Exception as e:
        logger.exception("Unexpected error in main: {}", e)


if __name__ == "__main__":
    main()
