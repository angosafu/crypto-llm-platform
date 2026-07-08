from datetime import datetime

from backend.app.indicator_ssot import (
    calculate_vwap_series,
    ema_series_first_seed,
    ema_series_sma_seed,
    filter_closed_1m_candles,
    resample_ohlcv_by_time,
)


def _mk_candle(ts: datetime, value: float) -> dict:
    return {
        "timestamp": ts,
        "open": value,
        "high": value + 1.0,
        "low": value - 1.0,
        "close": value + 0.5,
        "volume": 1.0,
    }


def test_filter_closed_1m_candles_drops_open_bucket():
    candles = [
        _mk_candle(datetime(2026, 2, 16, 12, 0), 10),
        _mk_candle(datetime(2026, 2, 16, 12, 1), 11),
        _mk_candle(datetime(2026, 2, 16, 12, 2), 12),
    ]
    out = filter_closed_1m_candles(candles, now_utc=datetime(2026, 2, 16, 12, 2, 30))
    assert len(out) == 2
    assert out[-1]["timestamp"] == datetime(2026, 2, 16, 12, 1)


def test_resample_ohlcv_by_time_complete_only():
    candles = []
    base = datetime(2026, 2, 16, 12, 2)
    for i in range(10):  # 12:02..12:11
        candles.append(_mk_candle(base.replace(minute=2 + i), float(i)))

    agg = resample_ohlcv_by_time(candles, minutes=5, complete_only=True)
    assert len(agg) == 1
    bucket = agg[0]
    assert bucket["timestamp"] == datetime(2026, 2, 16, 12, 5)
    assert bucket["open"] == 3.0
    assert bucket["close"] == 7.5
    assert bucket["source_count"] == 5


def test_vwap_series_daily_reset():
    closes = [100.0, 110.0, 120.0]
    highs = [100.0, 110.0, 120.0]
    lows = [100.0, 110.0, 120.0]
    volumes = [1.0, 1.0, 1.0]
    timestamps = [
        datetime(2026, 2, 15, 23, 58),
        datetime(2026, 2, 15, 23, 59),
        datetime(2026, 2, 16, 0, 0),
    ]
    out = calculate_vwap_series(
        closes=closes,
        volumes=volumes,
        highs=highs,
        lows=lows,
        timestamps=timestamps,
        reset_daily_utc=True,
    )
    assert out == [100.0, 105.0, 120.0]


def test_ema_seed_methods_are_different():
    values = [float(i) for i in range(1, 11)]
    ema_sma = ema_series_sma_seed(values, 3)
    ema_first = ema_series_first_seed(values, 3)
    assert ema_sma[2] == 2.0
    assert ema_first[2] != ema_sma[2]

