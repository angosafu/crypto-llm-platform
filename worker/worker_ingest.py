
import asyncio
import json
import logging
from datetime import datetime
import websockets
from urllib.request import urlopen
from urllib.parse import urlencode
from sqlalchemy.orm import Session
from worker.candle_builder import CandleBuilder

# Imports de Backend (requiere PYTHONPATH=. o similar)
from backend.app.database import SessionLocal
from backend.app.models import Asset, PriceMinute, SystemStatus

# Configuración básica
logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)s - %(message)s')
logger = logging.getLogger("StreamIngest")

# OKX WebSocket URL
OKX_WS_URL = "wss://ws.okx.com:8443/ws/v5/public"
OKX_PUBLIC_INSTRUMENTS_URL = "https://www.okx.com/api/v5/public/instruments"

class OKXStreamIngest:
    def __init__(self):
        self.builder = CandleBuilder(interval_minutes=1)
        self.ws = None
        self.asset_map = {} # Map OKX_Symbol (BTC-USDT-SWAP) -> Asset DB Object
        self.reverse_symbol_map = {} # Map Clean_Symbol (BTCUSDT) -> OKX_Symbol
        self.contract_value_map = {} # Map OKX_Symbol -> ctVal (base units per contract)

        self._load_assets()

    def _get_contract_value(self, okx_symbol: str) -> float:
        """
        Fetches ctVal from OKX public instruments endpoint.
        Returns 1.0 as fail-safe to preserve legacy behavior if API is unavailable.
        """
        if okx_symbol in self.contract_value_map:
            return self.contract_value_map[okx_symbol]
        try:
            query = urlencode({"instType": "SWAP", "instId": okx_symbol})
            url = f"{OKX_PUBLIC_INSTRUMENTS_URL}?{query}"
            with urlopen(url, timeout=8) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            data = payload.get("data") or []
            if data:
                ct_val = float(data[0].get("ctVal", 1.0))
                if ct_val > 0:
                    self.contract_value_map[okx_symbol] = ct_val
                    return ct_val
        except Exception as e:
            logger.warning(f"⚠️ ctVal lookup failed for {okx_symbol}: {e}")
        self.contract_value_map[okx_symbol] = 1.0
        return 1.0

    def _load_assets(self):
        """Carga activos activos de la DB y construye mapa de símbolos."""
        db: Session = SessionLocal()
        try:
            assets = db.query(Asset).filter(Asset.is_active == True).all()
            count = 0
            for asset in assets:
                # Asumimos que asset.symbol es formato Binance "BTCUSDT"
                # Convertimos a formato OKX Swap: "BTC-USDT-SWAP"
                # TODO: Mejorar lógica si soportamos Spot u otros pares
                
                # Intento heurístico: BTCUSDT -> BTC-USDT-SWAP
                base = asset.symbol.replace("USDT", "")
                okx_symbol = f"{base}-USDT-SWAP"
                
                self.asset_map[okx_symbol] = asset.id
                self.reverse_symbol_map[asset.symbol] = okx_symbol
                self.contract_value_map[okx_symbol] = self._get_contract_value(okx_symbol)
                count += 1
            
            logger.info(f"✅ Cargados {count} activos desde DB para monitoreo.")
            logger.info(f"   Ejemplos: {list(self.asset_map.keys())[:3]}")
            
        except Exception as e:
            logger.error(f"❌ Error cargando assets: {e}")
        finally:
            db.close()

    async def connect_and_listen(self):
        """Conecta al WS de OKX y procesa mensajes."""
        if not self.asset_map:
            logger.warning("⚠️ No hay activos activos para monitorear. Saliendo.")
            return

        logger.info(f"🔌 Conectando a OKX WebSocket: {OKX_WS_URL}")
        
        while True:
            try:
                async with websockets.connect(OKX_WS_URL) as websocket:
                    self.ws = websocket
                    logger.info("✅ Conexión establecida.")
                    
                    # Suscribirse al canal de trades para todos los activos cargados
                    symbols_to_sub = list(self.asset_map.keys())
                    # OKX permite max args por frame, pero para <100 suele estar bien.
                    # Si falla, dividir en chunks.
                    await self._subscribe(symbols_to_sub)

                    # Loop de recepción
                    last_hb = datetime.utcnow()
                    async for message_raw in websocket:
                        await self._process_message(message_raw)
                        
                        # Periodic Heartbeat inside loop (every ~30s)
                        if (datetime.utcnow() - last_hb).total_seconds() > 30:
                            await self._send_heartbeat()
                            last_hb = datetime.utcnow()
            
            except Exception as e:
                logger.error(f"🔥 Error en conexión WS (Reintentando en 5s): {e}")
                await asyncio.sleep(5)
            
            # 💓 Heartbeat even if disconnected (to show it's trying)
            await self._send_heartbeat(status="retrying")

    async def _send_heartbeat(self, status="running"):
        db = SessionLocal()
        try:
            hb = db.query(SystemStatus).filter(SystemStatus.service_name == "worker_ingest").first()
            if not hb:
                hb = SystemStatus(service_name="worker_ingest")
                db.add(hb)
            hb.last_heartbeat = datetime.utcnow()
            hb.status = status
            hb.details = json.dumps({"monitored_assets": len(self.asset_map)})
            db.commit()
        except Exception as e:
            logger.warning(f"⚠️ Heartbeat ingest failed: {e}")
        finally:
            db.close()

    async def _subscribe(self, symbols):
        """Envía el payload de suscripción."""
        # Chunking subscriptions just in case
        chunk_size = 50
        for i in range(0, len(symbols), chunk_size):
            batch = symbols[i:i+chunk_size]
            args = [{"channel": "trades", "instId": sym} for sym in batch]
            payload = {
                "op": "subscribe",
                "args": args
            }
            await self.ws.send(json.dumps(payload))
            logger.info(f"📡 Suscripción enviada lote {i//chunk_size + 1} ({len(batch)} syms)")

    async def _process_message(self, message_raw):
        """Parsea el mensaje JSON y alimenta al CandleBuilder."""
        try:
            data = json.loads(message_raw)
            
            # Ignorar eventos de login/subscribe
            if "event" in data:
                return

            if "data" in data:
                for trade in data["data"]:
                    # OKX Trade Format:
                    # {'instId': 'BTC-USDT-SWAP', 'px': '102000.5', 'sz': '0.01', 'ts': '169...'}
                    
                    okx_symbol = trade.get("instId")
                    price = float(trade.get("px"))
                    
                    # El 'sz' en OKX Swap suele ser número de contratos.
                    # Para volumen real en base asset, necesitaríamos contractValue.
                    # Por simplicidad ahora, usaremos sz como proxy de volumen o lo logueamos tal cual.
                    # Si queremos volume exacto en USDT aprox: sz * contract_val * price.
                    # Asumiremos sz crudo por ahora, sabiendo que en Binance es monto en Base Asset.
                    # Ajuste futuro: Consultar Instruments de OKX para ver 'ctVal'.
                    size = float(trade.get("sz")) 
                    
                    ts_ms = int(trade.get("ts"))
                    timestamp = datetime.utcfromtimestamp(ts_ms / 1000.0)
                    
                    # Verificar si nos importa este símbolo

                    # Alimentar al Builder con el objeto DB ID ya resuelto si queremos,
                    if okx_symbol in self.asset_map:
                        # 1. Alimentar builder
                        closed_candle = self.builder.process_trade(okx_symbol, price, size, timestamp)
                        
                        # 2. Si cerró vela...
                        if closed_candle:
                            self._handle_candle_update(closed_candle)
                        
                        # 3. Y TAMBIÉN actualizar la vela actual en curso (Partial Candle)
                        # Esto permite que el bot y el frontend vean el precio LIVE
                        current_candle = self.builder.active_candles.get(okx_symbol)
                        if current_candle:
                            self._handle_candle_update(current_candle)

        except Exception as e:
            logger.error(f"❌ Error procesando mensaje: {e}")

    def _handle_candle_update(self, candle):
        """Guarda la vela (parcial o cerrada) en la DB."""
        asset_id = self.asset_map.get(candle.symbol)
        if not asset_id:
            return
        ct_val = self.contract_value_map.get(candle.symbol, 1.0)
        volume_raw = float(candle.volume or 0.0)
        volume_base = volume_raw * ct_val
        volume_quote = volume_base * float(candle.close or 0.0)

        # Optimización: No abrir session para cada tick si es muy frecuente,
        # pero para ~10-20 activos y SQLite local es aceptable por ahora.
        # Idealmente usaríamos un buffer o batch cada 1-2 segs.
        db = SessionLocal()
        try:
            timestamp_floor = candle.start_time
            
            # Check si ya existe
            existing = db.query(PriceMinute).filter(
                PriceMinute.asset_id == asset_id,
                PriceMinute.timestamp == timestamp_floor
            ).first()

            if existing:
                existing.open = candle.open
                existing.high = candle.high
                existing.low = candle.low
                existing.close = candle.close
                existing.volume = candle.volume
                existing.volume_raw = volume_raw
                existing.volume_base = volume_base
                existing.volume_quote = volume_quote
                # No logueamos cada tick para no saturar consola
                # logger.debug(f"🔄 {candle.symbol} Live Update.")
            else:
                pm = PriceMinute(
                    asset_id=asset_id,
                    timestamp=timestamp_floor,
                    open=candle.open,
                    high=candle.high,
                    low=candle.low,
                    close=candle.close,
                    volume=candle.volume,
                    volume_raw=volume_raw,
                    volume_base=volume_base,
                    volume_quote=volume_quote,
                )
                db.add(pm)
                
            db.commit()

        except Exception as e:
            # Capturar error de integridad (Duplicate entry) específico
            is_integrity_error = "UNIQUE constraint failed" in str(e) or "IntegrityError" in str(e)
            
            db.rollback()
            
            if is_integrity_error:
                # Si falló por duplicado, es que se insertó concurrentemente.
                # Intentamos actualizar el registro existente.
                try:
                    existing = db.query(PriceMinute).filter(
                        PriceMinute.asset_id == asset_id,
                        PriceMinute.timestamp == timestamp_floor
                    ).first()
                    
                    if existing:
                        existing.open = candle.open
                        existing.high = candle.high
                        existing.low = candle.low
                        existing.close = candle.close
                        existing.volume = candle.volume
                        existing.volume_raw = volume_raw
                        existing.volume_base = volume_base
                        existing.volume_quote = volume_quote
                        db.commit()
                        # logger.info(f"♻️ Recuperado de colisión: updated {candle.symbol}")
                except Exception as e2:
                    logger.error(f"❌ Error recuperando colisión {candle.symbol}: {e2}")
            else:
                logger.error(f"❌ Error guardando vela {candle.symbol}: {e}")
        finally:
            db.close()

if __name__ == "__main__":
    ingestor = OKXStreamIngest()
    try:
        asyncio.run(ingestor.connect_and_listen())
    except KeyboardInterrupt:
        logger.info("🛑 Deteniendo ingestor...")
