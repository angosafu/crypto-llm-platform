import ccxt
import os
import csv
import json
import re
import time
import uuid
from decimal import Decimal, InvalidOperation
from datetime import datetime
from dotenv import load_dotenv
from typing import Optional, Dict, Any

load_dotenv()

class OKXClient:
    def __init__(self, dry_run: bool = False):
        self.api_key = os.getenv("OKX_API_KEY")
        self.secret = os.getenv("OKX_SECRET") or os.getenv("OKX_SECRET_KEY")
        self.password = os.getenv("OKX_PASSPHRASE")
        self.dry_run = dry_run

        self.exchange = ccxt.okx({
            "apiKey": self.api_key,
            "secret": self.secret,
            "password": self.password,
            "enableRateLimit": True,
            "options": {
                "defaultType": "swap",  # Perpetual swaps
            }
        })

        self.exchange.load_markets()
        self._position_mode_cache: Dict[str, str] = {}
        self.max_retry_attempts = max(0, int(os.getenv("OKX_MAX_RETRY_ATTEMPTS", "2")))
        self.retry_backoff_sec = max(0.0, float(os.getenv("OKX_RETRY_BACKOFF_SEC", "0.35")))

    # -----------------------------
    # Helpers
    # -----------------------------
    def _normalize_symbol(self, symbol_raw: str) -> str:
        s = symbol_raw.strip().upper()

        if "/USDT:USDT" in s:
            base = s.split("/")[0]
            return f"{base}/USDT:USDT"

        if "/" in s:
            base = s.split("/")[0]
            return f"{base}/USDT:USDT"

        if "-" in s:
            base = s.split("-")[0]
            return f"{base}/USDT:USDT"

        if s.endswith("USDT"):
            base = s[:-4]
            return f"{base}/USDT:USDT"

        return f"{s}/USDT:USDT"

    def _build_attach_algo_tp_sl(self, tp: float, sl: float) -> dict:
        # Trigger = LAST (lo que pediste)
        return {
            "attachAlgoOrds": [{
                "tpTriggerPx": str(tp),
                "tpOrdPx": "-1",
                "tpTriggerPxType": "last",
                "slTriggerPx": str(sl),
                "slOrdPx": "-1",
                "slTriggerPxType": "last",
            }]
        }

    def _validate_tp_sl(self, direction: str, entry: float, tp: float, sl: float):
        if direction == "LONG":
            if not (sl < entry):
                return f"SL inválido para LONG: SL({sl}) debe ser < Entry({entry})"
            if not (tp > entry):
                return f"TP inválido para LONG: TP({tp}) debe ser > Entry({entry})"
        elif direction == "SHORT":
            if not (sl > entry):
                return f"SL inválido para SHORT: SL({sl}) debe ser > Entry({entry})"
            if not (tp < entry):
                return f"TP inválido para SHORT: TP({tp}) debe ser < Entry({entry})"
        return None

    def _log_trade(self, symbol, side, price, sl, tp, contracts, order_id):
        try:
            file_path = "logs/okx_trades.csv"
            file_exists = os.path.isfile(file_path)
            
            with open(file_path, mode="a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                if not file_exists:
                    writer.writerow(["Timestamp", "Symbol", "Type", "EntryPrice", "SL", "TP", "Contracts", "OrderID"])
                
                writer.writerow([
                    datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
                    symbol,
                    side.upper(),
                    price,
                    sl,
                    tp,
                    contracts,
                    order_id
                ])
                print(f"📝 Trade registrado en {file_path}")
        except Exception as e:
            print(f"⚠️ Error escribiendo log de trade: {e}")

    def _log_error(self, symbol, msg):
        try:
            file_path = "logs/okx_errors.csv"
            file_exists = os.path.isfile(file_path)
            with open(file_path, mode="a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                if not file_exists:
                    writer.writerow(["Timestamp", "Symbol", "Error"])
                writer.writerow([
                    datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
                    symbol,
                    str(msg)
                ])
        except Exception as e:
            print(f"⚠️ Error escribiendo log de error OKX: {e}")

    def _log_rejection_event(self, event: Dict[str, Any]):
        try:
            os.makedirs("logs", exist_ok=True)
            file_path = "logs/okx_rejections.jsonl"
            with open(file_path, mode="a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
        except Exception as e:
            print(f"⚠️ Error escribiendo rechazo estructurado OKX: {e}")

    def _safe_float(self, value: Any, default: float = 0.0) -> float:
        try:
            return float(value)
        except Exception:
            return default

    def _pick_first_positive(self, payload: Dict[str, Any], keys: list[str], default: float = 0.0) -> float:
        for k in keys:
            if k not in payload:
                continue
            v = self._safe_float(payload.get(k), 0.0)
            if v > 0:
                return v
        return default

    def _extract_order_levels(self, signal_data: Dict[str, Any]) -> Dict[str, float]:
        entry = self._pick_first_positive(
            signal_data,
            ["price", "entry", "entry_price", "limit_price"],
            default=0.0,
        )
        sl = self._pick_first_positive(
            signal_data,
            ["sl", "sl_price", "stop_loss", "stop_loss_price"],
            default=0.0,
        )
        tp = self._pick_first_positive(
            signal_data,
            [
                "tp",
                "tp1",
                "tp1_price",
                "take_profit",
                "take_profit_price",
                "tp2",
                "tp2_price",
            ],
            default=0.0,
        )
        return {"entry": entry, "sl": sl, "tp": tp}

    def _extract_error_code(self, err_msg: str) -> Optional[str]:
        txt = str(err_msg)
        patterns = [
            r'"code"\s*:\s*"?(?P<code>\d+)"?',
            r"\bcode\s*[:=]\s*\"?(?P<code>\d+)",
        ]
        for pattern in patterns:
            match = re.search(pattern, txt, flags=re.IGNORECASE)
            if match:
                return match.group("code")
        return None

    def _classify_error(self, err_msg: str) -> Dict[str, Any]:
        raw = str(err_msg)
        txt = raw.lower()
        txt_compact = txt.replace(" ", "")
        code = self._extract_error_code(raw)

        error_class = "UNKNOWN"
        retryable = False

        if "posside" in txt_compact:
            error_class = "POS_SIDE"
        elif (
            "precision" in txt
            or "tick size" in txt
            or "lot size" in txt
            or "invalid price" in txt
            or "invalid amount" in txt
        ):
            error_class = "PRECISION"
        elif (
            "insufficient" in txt
            or "not enough" in txt
            or "balance" in txt
            or code in {"51008", "51011", "51017"}
        ):
            error_class = "INSUFFICIENT_MARGIN"
        elif (
            "rate limit" in txt
            or "too many requests" in txt
            or code in {"429", "50011"}
        ):
            error_class = "RATE_LIMIT"
            retryable = True
        elif (
            "network" in txt
            or "timeout" in txt
            or "timed out" in txt
            or "connection" in txt
        ):
            error_class = "NETWORK"
            retryable = True
        elif (
            "system busy" in txt
            or "temporarily unavailable" in txt
            or "internal error" in txt
            or code in {"50004", "50026"}
        ):
            error_class = "EXCHANGE_TEMP"
            retryable = True
        elif ("clordid" in txt_compact) and ("duplicate" in txt or "repeated" in txt):
            error_class = "DUPLICATE_CL_ORD_ID"

        return {
            "error_class": error_class,
            "error_code": code,
            "retryable": retryable,
        }

    def _build_cl_ord_id(self, symbol: str, direction: str, payload: Optional[dict] = None, suffix: str = "") -> str:
        if isinstance(payload, dict):
            existing = str(payload.get("clOrdId") or payload.get("clordid") or "").strip()
            if existing:
                existing_clean = re.sub(r"[^A-Za-z0-9]", "", existing)[:32]
                if existing_clean:
                    return existing_clean

        base = symbol.split("/")[0] or "UNK"
        side = "L" if direction == "LONG" else "S"
        stamp = datetime.utcnow().strftime("%m%d%H%M%S")
        rand = uuid.uuid4().hex[:8]
        raw_id = f"BOT{base[:8]}{side}{stamp}{rand}{suffix[:2]}"
        return re.sub(r"[^A-Za-z0-9]", "", raw_id)[:32]

    def _build_order_params(
        self,
        mode: str,
        pos_side: str,
        tp_prec: str,
        sl_prec: str,
        cl_ord_id: str,
    ) -> Dict[str, Any]:
        params = {
            "tdMode": "isolated",
            "clOrdId": cl_ord_id,
            "attachAlgoOrds": [
                {
                    "tpTriggerPx": str(tp_prec),
                    "tpOrdPx": "-1",
                    "tpTriggerPxType": "last",
                    "slTriggerPx": str(sl_prec),
                    "slOrdPx": "-1",
                    "slTriggerPxType": "last",
                }
            ],
        }
        if mode == "hedge":
            params["posSide"] = pos_side
        return params

    def _precision_normalize_and_validate(
        self,
        symbol: str,
        market: Dict[str, Any],
        direction: str,
        entry: float,
        tp: float,
        sl: float,
        contracts: float,
    ) -> Dict[str, Any]:
        contracts_prec = self._to_decimal_str(self.exchange.amount_to_precision(symbol, contracts))
        price_prec = self._to_decimal_str(self.exchange.price_to_precision(symbol, entry))
        tp_prec = self._to_decimal_str(self.exchange.price_to_precision(symbol, tp))
        sl_prec = self._to_decimal_str(self.exchange.price_to_precision(symbol, sl))

        amount_val = self._safe_float(contracts_prec, -1.0)
        entry_val = self._safe_float(price_prec, -1.0)
        tp_val = self._safe_float(tp_prec, -1.0)
        sl_val = self._safe_float(sl_prec, -1.0)

        if amount_val <= 0:
            return {
                "ok": False,
                "error_class": "PREVALIDATION",
                "message": f"Cantidad contratos inválida: {contracts_prec}",
            }
        if entry_val <= 0 or tp_val <= 0 or sl_val <= 0:
            return {
                "ok": False,
                "error_class": "PREVALIDATION",
                "message": f"Niveles inválidos tras precisión (entry={price_prec}, tp={tp_prec}, sl={sl_prec})",
            }

        tp_sl_msg = self._validate_tp_sl(direction, entry_val, tp_val, sl_val)
        if tp_sl_msg:
            return {"ok": False, "error_class": "PREVALIDATION", "message": tp_sl_msg}

        limits = market.get("limits", {}) or {}
        amount_min = self._safe_float((limits.get("amount") or {}).get("min"), 0.0)
        price_min = self._safe_float((limits.get("price") or {}).get("min"), 0.0)
        cost_min = self._safe_float((limits.get("cost") or {}).get("min"), 0.0)
        contract_size = self._safe_float(market.get("contractSize"), 1.0) or 1.0
        notional = amount_val * entry_val * contract_size

        if amount_min > 0 and amount_val < amount_min:
            return {
                "ok": False,
                "error_class": "PREVALIDATION",
                "message": f"Cantidad {amount_val} < mínimo {amount_min}",
            }
        if price_min > 0 and entry_val < price_min:
            return {
                "ok": False,
                "error_class": "PREVALIDATION",
                "message": f"Precio {entry_val} < mínimo {price_min}",
            }
        if cost_min > 0 and notional < cost_min:
            return {
                "ok": False,
                "error_class": "PREVALIDATION",
                "message": f"Notional {notional:.6f} < mínimo {cost_min}",
            }

        return {
            "ok": True,
            "contracts_prec": contracts_prec,
            "price_prec": price_prec,
            "tp_prec": tp_prec,
            "sl_prec": sl_prec,
            "amount_val": amount_val,
            "entry_val": entry_val,
            "tp_val": tp_val,
            "sl_val": sl_val,
        }

    def get_open_positions(self):
        """
        Retorna lista de DICT con detalles: {symbol, side (long/short), size, mgnMode}
        """
        if not self.api_key: return []
        try:
            positions = self.exchange.fetch_positions()
            active = []
            for p in positions:
                # CCXT structure: 'side': 'long'/'short', 'contracts': size
                size = float(p.get('contracts') or p.get('info', {}).get('pos') or 0)
                if size != 0:
                    symbol_clean = p['symbol'].replace("/USDT:USDT", "USDT").replace("/", "")
                    active.append({
                        "symbol": symbol_clean,
                        "symbol_ccxt": p['symbol'], # Store raw symbol for execution
                        "side": p.get('side', 'unknown'), # long/short
                        "size": size,
                        "mgnMode": p.get('marginMode', 'isolated'),
                        "instId": p.get('info', {}).get('instId', ''),
                        "upl": float(p.get('info', {}).get('upl', 0))
                    })
            return active
        except Exception as e:
            print(f"⚠️ Error fetching open positions: {e}")
            return []

    def close_position(self, symbol: str, mgn_mode: str, pos_side: str):
        """
        Cierra posición a mercado (Panic Close / Trend Guard).
        """
        try:
            print(f"🚨 CLOSING POSITION {symbol} ({pos_side}) MARKET")
            # OKX requires specific parameters for closing
            # Option A: Market Order reducing position
            # Option B: Close Position endpoint (CCXT doesn't standardize nicely for all exchanges)
            
            # We use 'create_order' with reduceOnly=True or the specific OKX params via CCXT
            # For OKX Futures, closing is an opposing order.
            
            side_to_close = "sell" if pos_side == "long" else "buy"
            
            # Parametros especificos OKX para cierre total
            # mgnMode: isolated/cross
            # posSide: long/short (si estamos en hedge mode)
            
            # TRUCO: Enviamos orden MARKET con size suficiente o usamos flag 'close position' si existe?
            # CCXT OKX: params={'mgnMode': 'isolated', 'posSide': 'long'}
            
            # Best practice: Fetch position size first, then execute opposing order equal to size.
            # But here we assume the caller knows there is a position.
            
            # Let's try sending a large opposing market order with reduceOnly? No.
            # Better: Use the 'close_position' custom method if implemented in CCXT or raw request.
            # CCXT OKX implementa 'close_position' pero a veces es spot.
            
            # Vamos a iterar las posiciones actuales para obtener el size exacto y cerrar.
            positions = self.get_open_positions()
            target = next((p for p in positions if p["symbol"] == symbol and p["side"] == pos_side), None)
            
            if not target:
                print(f"⚠️ No position found to close for {symbol}")
                return False
                
            amount = abs(float(target["size"]))
            
            # Fix: Use the raw CCXT symbol (e.g. ADA/USDT:USDT) for execution
            symbol_exec = target.get("symbol_ccxt", symbol)

            params = {
                "tdMode": target.get("mgnMode", "isolated"),
                "posSide": pos_side, # long / short
                "reduceOnly": "true"
            }
            
            order = self.exchange.create_order(
                symbol=symbol_exec,
                type="market",
                side=side_to_close,
                amount=amount, 
                params=params
            )
            print(f"✅ Position Closed {symbol}: {order.get('id')}")
            self._log_trade(symbol, "CLOSE_" + pos_side.upper(), "MARKET", 0, 0, amount, order.get('id'))
            return True
            
        except Exception as e:
            err_msg = f"Close Error {symbol}: {e}"
            print(f"❌ {err_msg}")
            self._log_error(symbol, err_msg)
            return False

    def move_sl_to_breakeven(self, symbol: str, pos_side: str, entry_price: float):
        """
        Cancela los Stop Loss actuales y crea uno nuevo en el precio de entrada (Breakeven).
        Esto se llama cuando TP1 ha sido alcanzado.
        """
        try:
            print(f"🛡️ Intentando mover SL a Breakeven para {symbol} ({pos_side}) -> {entry_price}")
            
            symbol_exec = symbol
            # Fetch pending Algo Orders
            algo_orders = []
            if hasattr(self.exchange, "fetch_open_algo_orders"):
                algo_orders = self.exchange.fetch_open_algo_orders(symbol=symbol_exec)
            else:
                algo_orders = self.exchange.fetch_open_orders(symbol=symbol_exec, params={"ordType": "conditional"})

            sl_orders_to_cancel = [
                o['id'] for o in algo_orders 
                if o.get('info', {}).get('slTriggerPx') or (o.get('info', {}).get('ordType') == 'conditional')
            ]
            
            if sl_orders_to_cancel:
                try:
                    self.exchange.cancel_algo_orders(sl_orders_to_cancel, symbol_exec)
                    print(f"✅ Cancelados {len(sl_orders_to_cancel)} antiguos SL para {symbol}")
                except Exception as ce:
                    print(f"⚠️ Error cancelando antiguos SL: {ce} (pueden requerir cancelación manual o CCXT genérico falló)")
            
            # Create new SL at Breakeven
            # Si pos_side es long, SL se gatilla al caer cruzando entry_price (venta)
            side_to_close = "sell" if pos_side == "long" else "buy"
            sl_price_str = self._to_decimal_str(self.exchange.price_to_precision(symbol_exec, entry_price))
            
            params = {
                "tdMode": "isolated",
                "posSide": pos_side,
                "slTriggerPx": sl_price_str,
                "slTriggerPxType": "last",
                "slOrdPx": "-1" # Market close
            }

            # En OKX via CCXT, una orden Stop Loss pura a mercado se crea así:
            # exchange.create_order(symbol, type='market', side=side_to_close, amount=current_size, params={'stopLossPrice': entry_price})
            
            positions = self.get_open_positions()
            target = next((p for p in positions if p["symbol"] == symbol and p["side"] == pos_side), None)
            if not target:
                 print(f"⚠️ No se pudo mover SL a BE: Posición no encontrada para {symbol}")
                 return False
            
            amount = abs(float(target["size"]))
            
            # Using specific OKX v5 algo endpoint parameters mapped by CCXT:
            BE_order = self.exchange.create_order(
                symbol=target.get("symbol_ccxt", symbol),
                type="market",
                side=side_to_close,
                amount=amount,
                params={
                    "tdMode": target.get("mgnMode", "isolated"),
                    "posSide": pos_side,
                    "reduceOnly": "true",
                    "slTriggerPx": sl_price_str,
                    "slTriggerPxType": "last", # Trigger based on last price
                }
            )
            print(f"✅ SL Movido a Breakeven exitosamente para {symbol} en {sl_price_str}")
            return True

        except Exception as e:
            print(f"❌ Error moviendo SL a BE para {symbol}: {e}")
            return False

    def _to_decimal_str(self, val_str: str) -> str:
        """
        Garantiza formato decimal puro (sin notación científica/exponencial).
        Ej: '5.27e-06' -> '0.00000527'
        """
        raw = str(val_str)
        if "e" not in raw.lower():
            return raw
        try:
            dec = Decimal(raw)
            plain = format(dec, "f")
            return plain.rstrip("0").rstrip(".") or "0"
        except (InvalidOperation, ValueError):
            return raw

    # -----------------------------
    # Main
    # -----------------------------
    def _set_leverage(self, symbol: str, leverage: int, mgn_mode: str = "isolated"):
        try:
            # Primero intenta setear el leverage
            self.exchange.set_leverage(leverage, symbol, params={"mgnMode": mgn_mode})
            print(f"🔧 Leverage ajustado a {leverage}x ({mgn_mode}) para {symbol}")
        except Exception as e:
            print(f"⚠️ No se pudo ajustar leverage para {symbol} (puede que ya esté configurado o error API): {e}")

    def execute_order(self, signal_data: dict, symbol_raw: str):
        """
        Ejecuta orden en OKX:
        - Instrument: Perpetual Futures (swap)
        - Leverage: dinámico (payload `leverage`, fallback 10x)
        - Modo: isolated
        - Orden: LIMIT estándar (con attachAlgoOrds para SL/TP)
        - Size: (margin_pct balance * size_multiplier * leverage) / entry
        - TP: TP2 señal (o TP3 según config)
        - SL: SL señal
        """
        if not self.api_key or not self.secret or not self.password:
            return {"status": "error", "message": "Faltan credenciales OKX."}

        try:
            symbol = self._normalize_symbol(symbol_raw)
            market = self.exchange.market(symbol)

            direction = (signal_data.get("signal") or signal_data.get("side") or "").upper().strip()
            levels = self._extract_order_levels(signal_data)
            entry = levels["entry"]
            sl = levels["sl"]
            tp = levels["tp"]
            size_multiplier = self._safe_float(signal_data.get("size_multiplier", 1.0), 1.0)
            order_type = signal_data.get("order_type", "limit").lower()

            if direction not in ("LONG", "SHORT"):
                return {
                    "status": "error",
                    "message": f"signal debe ser LONG o SHORT. Recibido: {direction}",
                    "error_class": "PREVALIDATION",
                }

            leverage = max(1, int(round(self._safe_float(signal_data.get("leverage", 10), 10))))
            margin_pct = self._safe_float(signal_data.get("margin_pct", 0.10), 0.10)
            if margin_pct > 1.0 and margin_pct <= 100.0:
                margin_pct = margin_pct / 100.0
            if margin_pct <= 0:
                margin_pct = 0.10
            margin_pct = min(margin_pct, 0.95)
            self._set_leverage(symbol, leverage, "isolated")

            if entry <= 0:
                return {
                    "status": "error",
                    "message": "Entry price inválido.",
                    "error_class": "PREVALIDATION",
                }

            msg = self._validate_tp_sl(direction, entry, tp, sl)
            if msg:
                return {"status": "error", "message": msg, "error_class": "PREVALIDATION"}

            side = "buy" if direction == "LONG" else "sell"
            pos_side = "long" if direction == "LONG" else "short"

            balance = self.exchange.fetch_balance()
            usdt_free = self._safe_float(balance.get("USDT", {}).get("free"), 0.0)
            print(f"🔍 DEBUG EXEC: {symbol} Check Balance. Free: {usdt_free}")

            if usdt_free <= 0:
                return {
                    "status": "error",
                    "message": "No hay USDT free disponible.",
                    "error_class": "INSUFFICIENT_MARGIN",
                }

            margin_amount = usdt_free * margin_pct * size_multiplier
            if margin_amount < 5.0 and usdt_free > 5.0:
                margin_amount = 5.0

            base_amount = (margin_amount * leverage) / entry
            contract_size = self._safe_float(market.get("contractSize"), 1.0) or 1.0
            contracts = base_amount / contract_size

            # Garantizar TP mínimo de 1.5 USDT de ganancia nominal
            profit_usd = abs(tp - entry) * contracts * contract_size
            min_profit = 1.5
            if contracts > 0 and profit_usd < min_profit:
                delta = min_profit / (contracts * contract_size)
                if direction == "LONG":
                    tp = entry + delta
                else:
                    tp = entry - delta
                print(
                    f"🔧 Ajuste TP min $1: contracts={contracts:.6f} "
                    f"old_tp={tp_prec if 'tp_prec' in locals() else 'n/a'} new_tp={tp:.6f} "
                    f"delta={delta:.6f}"
                )

            print(
                f"🔍 DEBUG EXEC: {symbol} Sizing - MarginPct: {margin_pct:.4f} | "
                f"Margin: {margin_amount} | Base: {base_amount} | Contracts: {contracts}"
            )

            normalized = self._precision_normalize_and_validate(
                symbol=symbol,
                market=market,
                direction=direction,
                entry=entry,
                tp=tp,
                sl=sl,
                contracts=contracts,
            )
            if not normalized.get("ok"):
                err_msg = normalized.get("message", "Prevalidación de orden fallida")
                self._log_error(symbol, f"[PREVALIDATION] {err_msg}")
                return {
                    "status": "error",
                    "message": err_msg,
                    "error_class": normalized.get("error_class", "PREVALIDATION"),
                    "retryable": False,
                }

            contracts_prec = normalized["contracts_prec"]
            price_prec = normalized["price_prec"]
            tp_prec = normalized["tp_prec"]
            sl_prec = normalized["sl_prec"]

            cl_ord_id = self._build_cl_ord_id(symbol, direction, signal_data)
            preferred_mode = self._position_mode_cache.get(symbol, "hedge")
            mode_queue = [preferred_mode]
            total_attempts = 0
            attempt_log = []

            print(
                f"🚀 Enviando orden {symbol} {side} x{leverage} @ {price_prec} "
                f"[{order_type.upper()}] [SL:{sl_prec} TP:{tp_prec}] clOrdId={cl_ord_id} mode={preferred_mode}"
            )

            while mode_queue:
                mode = mode_queue.pop(0)
                retries = 0

                while True:
                    total_attempts += 1
                    params = self._build_order_params(
                        mode=mode,
                        pos_side=pos_side,
                        tp_prec=tp_prec,
                        sl_prec=sl_prec,
                        cl_ord_id=cl_ord_id,
                    )
                    try:
                        kwargs = {
                            "symbol": symbol,
                            "type": order_type,
                            "side": side,
                            "amount": contracts_prec,
                            "params": params,
                        }
                        if order_type == "limit":
                            kwargs["price"] = price_prec

                        order = self.exchange.create_order(**kwargs)
                        self._position_mode_cache[symbol] = mode
                        self._log_trade(
                            symbol,
                            side,
                            price_prec,
                            sl_prec,
                            tp_prec,
                            contracts_prec,
                            order.get("id", "N/A"),
                        )
                        if total_attempts > 1:
                            print(
                                f"✅ OKX recovered {symbol}: attempt={total_attempts} "
                                f"mode={mode} clOrdId={cl_ord_id}"
                            )
                        return order
                    except Exception as e_try:
                        err_msg = str(e_try)
                        err_meta = self._classify_error(err_msg)
                        attempt_payload = {
                            "ts": datetime.utcnow().isoformat(),
                            "symbol": symbol_raw,
                            "symbol_ccxt": symbol,
                            "side": side,
                            "direction": direction,
                            "mode": mode,
                            "attempt": total_attempts,
                            "error_message": err_msg,
                            "error_class": err_meta.get("error_class"),
                            "error_code": err_meta.get("error_code"),
                            "retryable": bool(err_meta.get("retryable")),
                            "clOrdId": cl_ord_id,
                            "entry_price": price_prec,
                            "sl_price": sl_prec,
                            "tp_price": tp_prec,
                            "contracts": contracts_prec,
                        }
                        attempt_log.append(attempt_payload)
                        self._log_rejection_event(attempt_payload)
                        self._log_error(
                            symbol,
                            (
                                f"[{err_meta.get('error_class')}] "
                                f"attempt={total_attempts} mode={mode} clOrdId={cl_ord_id} {err_msg}"
                            ),
                        )

                        if err_meta.get("error_class") == "POS_SIDE":
                            alt_mode = "net" if mode == "hedge" else "hedge"
                            if alt_mode not in mode_queue:
                                mode_queue.append(alt_mode)
                            print(f"🔁 Switching pos mode for {symbol}: {mode} -> {alt_mode}")
                            break

                        if err_meta.get("retryable") and retries < self.max_retry_attempts:
                            retries += 1
                            backoff = self.retry_backoff_sec * retries
                            if backoff > 0:
                                time.sleep(backoff)
                            continue

                        return {
                            "status": "error",
                            "message": err_msg,
                            "error_class": err_meta.get("error_class"),
                            "error_code": err_meta.get("error_code"),
                            "retryable": bool(err_meta.get("retryable")),
                            "attempts": total_attempts,
                            "mode": mode,
                            "clOrdId": cl_ord_id,
                            "attempt_log": attempt_log,
                        }

            last_attempt = attempt_log[-1] if attempt_log else {}
            return {
                "status": "error",
                "message": last_attempt.get("error_message", "Order failed after retries"),
                "error_class": last_attempt.get("error_class", "UNKNOWN"),
                "error_code": last_attempt.get("error_code"),
                "retryable": False,
                "attempts": total_attempts,
                "mode": last_attempt.get("mode"),
                "clOrdId": cl_ord_id,
                "attempt_log": attempt_log,
            }

        except Exception as e:
            err_msg = f"Client Error: {str(e)}"
            self._log_error(symbol_raw, err_msg)
            print(f"❌ {err_msg}")
            return {"status": "error", "message": err_msg, "error_class": "CLIENT"}

        # Guardarraíl final: nunca devolver None.
        # Si llegamos aquí sin retornar, algo salió silenciosamente mal.
        return {
            "status": "error",
            "message": "Empty response from OKX (no id/status)",
            "error_class": "INVALID_RESPONSE",
            "retryable": False,
            "attempts": total_attempts,
            "mode": preferred_mode,
            "clOrdId": cl_ord_id,
            "attempt_log": attempt_log,
        }

    # --- PHASE F: PARTIAL TP EXECUTION ---
    # --- PHASE F: PARTIAL TP EXECUTION ---
    def execute_split_order(self, payload_a: dict, payload_b: Optional[dict] = None):
        """
        Ejecuta dos órdenes simultáneas para simular TP Parcial.
        Refactored for Robustness & Option A Architecture.
        """
        payload_a_exec = dict(payload_a or {})
        payload_b_exec = dict(payload_b or {}) if payload_b else None
        symbol_raw = payload_a_exec.get("symbol")
        print(f"⚖️ SPLIT EXECUTION START: {symbol_raw}")

        # Idempotencia por orden lógica A/B en un mismo split.
        # Si ya viene clOrdId desde arriba se respeta tal cual.
        side_a = str(payload_a_exec.get("signal") or payload_a_exec.get("side") or "").upper()
        if side_a.startswith("ENTRY_"):
            side_a = side_a.replace("ENTRY_", "")
        if "clOrdId" not in payload_a_exec and "clordid" not in payload_a_exec:
            payload_a_exec["clOrdId"] = self._build_cl_ord_id(
                self._normalize_symbol(symbol_raw or ""),
                side_a if side_a in ("LONG", "SHORT") else "LONG",
                payload_a_exec,
                suffix="A",
            )
        if payload_b_exec:
            side_b = str(payload_b_exec.get("signal") or payload_b_exec.get("side") or "").upper()
            if side_b.startswith("ENTRY_"):
                side_b = side_b.replace("ENTRY_", "")
            if "clOrdId" not in payload_b_exec and "clordid" not in payload_b_exec:
                payload_b_exec["clOrdId"] = self._build_cl_ord_id(
                    self._normalize_symbol(symbol_raw or ""),
                    side_b if side_b in ("LONG", "SHORT") else "LONG",
                    payload_b_exec,
                    suffix="B",
                )
        
        # Helper check
        def is_success(r):
            return r and isinstance(r, dict) and "id" in r and r.get("status") != "error"

        # 1. Execute Order A
        res_a = self.execute_order(payload_a_exec, symbol_raw)
        success_a = is_success(res_a)
        
        if not success_a:
             print(f"❌ Split Execution Aborted: Order A failed. Reason: {res_a.get('message')}")
             return {
                 "status": "split_failed",
                 "reason": "Order A failed",
                 "order_a": res_a,
                 "order_b": None
             }
             
        order_a_id = res_a.get("id")
        
        # 2. Execute Order B (if requested)
        res_b = None
        success_b = False
        
        if payload_b_exec:
            res_b = self.execute_order(payload_b_exec, symbol_raw)
            success_b = is_success(res_b)
        
        # 3. Construct Response
        if payload_b_exec:
            # Split Case
            if success_b:
                return {
                    "status": "split_success",
                    "order_a": res_a,
                    "order_b": res_b
                }
            else:
                print(f"⚠️ Split Partial: Order A {order_a_id} OK, Order B failed.")
                return {
                    "status": "partial_success", 
                    "message": "Order A filled, Order B failed",
                    "order_a": res_a,
                    "order_b": res_b # Contains error details
                }
        else:
            # Single / Fallback Case
            return {
                "status": "split_success_single",
                "order_a": res_a,
                "order_b": None
            }
