from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Sequence


def _get_field(candle: Any, name: str, default: Any = None) -> Any:
    if isinstance(candle, dict):
        return candle.get(name, default)
    return getattr(candle, name, default)


def floor_timestamp_utc(ts: datetime, minutes: int) -> datetime:
    if minutes <= 0:
        raise ValueError("minutes must be > 0")
    floored_minute = (ts.minute // minutes) * minutes
    return ts.replace(minute=floored_minute, second=0, microsecond=0)


def filter_closed_1m_candles(candles: Sequence[Any], now_utc: datetime | None = None) -> list[Any]:
    """
    Returns a chronologically sorted candle list excluding the current open 1m bar.
    """
    if not candles:
        return []

    ordered = sorted(candles, key=lambda c: _get_field(c, "timestamp"))
    last_ts = _get_field(ordered[-1], "timestamp")
    if not isinstance(last_ts, datetime):
        return ordered

    ref_now = now_utc or datetime.utcnow()
    open_bucket_ts = ref_now.replace(second=0, microsecond=0)

    if last_ts >= open_bucket_ts:
        return ordered[:-1]
    return ordered


def resample_ohlcv_by_time(
    candles: Sequence[Any],
    minutes: int,
    complete_only: bool = False,
) -> list[dict[str, Any]]:
    """
    Time-aligned OHLCV resampling anchored to UTC minute buckets.
    """
    if minutes <= 0:
        raise ValueError("minutes must be > 0")
    if not candles:
        return []

    ordered = sorted(candles, key=lambda c: _get_field(c, "timestamp"))
    bucket_map: dict[datetime, list[Any]] = {}

    for candle in ordered:
        ts = _get_field(candle, "timestamp")
        if not isinstance(ts, datetime):
            continue
        bucket_ts = floor_timestamp_utc(ts, minutes)
        bucket_map.setdefault(bucket_ts, []).append(candle)

    aggregated: list[dict[str, Any]] = []
    for bucket_ts in sorted(bucket_map.keys()):
        bucket = sorted(bucket_map[bucket_ts], key=lambda c: _get_field(c, "timestamp"))
        if not bucket:
            continue
        if complete_only and len(bucket) < minutes:
            continue

        first = bucket[0]
        last = bucket[-1]
        high = max(float(_get_field(c, "high", 0.0) or 0.0) for c in bucket)
        low = min(float(_get_field(c, "low", 0.0) or 0.0) for c in bucket)
        volume = sum(float(_get_field(c, "volume", 0.0) or 0.0) for c in bucket)

        aggregated.append(
            {
                "timestamp": bucket_ts,
                "open": float(_get_field(first, "open", 0.0) or 0.0),
                "high": high,
                "low": low,
                "close": float(_get_field(last, "close", 0.0) or 0.0),
                "volume": volume,
                "source_count": len(bucket),
            }
        )

    return aggregated


def calculate_vwap_series(
    closes: Sequence[float | None],
    volumes: Sequence[float | None],
    highs: Sequence[float | None] | None = None,
    lows: Sequence[float | None] | None = None,
    timestamps: Sequence[datetime] | None = None,
    reset_daily_utc: bool = False,
) -> list[float | None]:
    if not closes:
        return []

    n = min(len(closes), len(volumes))
    out: list[float | None] = []
    cum_pv = 0.0
    cum_vol = 0.0
    last_day_key = None

    for i in range(n):
        c = closes[i]
        v = volumes[i]

        if c is None or v is None:
            out.append(None)
            continue

        if reset_daily_utc and timestamps and i < len(timestamps):
            ts = timestamps[i]
            day_key = ts.date() if isinstance(ts, datetime) else str(ts)[:10]
            if last_day_key is None or day_key != last_day_key:
                cum_pv = 0.0
                cum_vol = 0.0
                last_day_key = day_key

        if highs is not None and lows is not None and i < len(highs) and i < len(lows):
            h = highs[i]
            l = lows[i]
            if h is not None and l is not None:
                price_ref = (float(h) + float(l) + float(c)) / 3.0
            else:
                price_ref = float(c)
        else:
            price_ref = float(c)

        vv = float(v)
        cum_pv += price_ref * vv
        cum_vol += vv
        out.append(cum_pv / cum_vol if cum_vol != 0 else None)

    return out


def calculate_vwap_from_candles(
    candles: Sequence[Any],
    reset_daily_utc: bool = True,
) -> list[float | None]:
    if not candles:
        return []
    closes = [float(_get_field(c, "close", 0.0) or 0.0) for c in candles]
    highs = [float(_get_field(c, "high", 0.0) or 0.0) for c in candles]
    lows = [float(_get_field(c, "low", 0.0) or 0.0) for c in candles]
    volumes = [float(_get_field(c, "volume", 0.0) or 0.0) for c in candles]
    timestamps = [_get_field(c, "timestamp") for c in candles]
    return calculate_vwap_series(
        closes=closes,
        volumes=volumes,
        highs=highs,
        lows=lows,
        timestamps=timestamps,
        reset_daily_utc=reset_daily_utc,
    )


def ema_series_sma_seed(values: Sequence[float | None], period: int) -> list[float | None]:
    clean = [v for v in values if v is not None]
    if len(clean) < period:
        return [None] * len(values)

    k = 2.0 / (period + 1.0)
    ema: list[float | None] = [None] * (period - 1)
    seed = sum(float(v) for v in clean[:period]) / float(period)
    ema.append(seed)
    curr = seed

    for i in range(period, len(values)):
        val = values[i]
        if val is None:
            ema.append(curr)
        else:
            curr = float(val) * k + curr * (1.0 - k)
            ema.append(curr)
    return ema


def ema_series_first_seed(values: Sequence[float | None], period: int) -> list[float]:
    if not values:
        return []
    k = 2.0 / (period + 1.0)
    first = values[0]
    ema = float(first) if first is not None else 0.0
    out: list[float] = []
    for i, value in enumerate(values):
        price = float(value) if value is not None else ema
        if i > 0:
            ema = price * k + ema * (1.0 - k)
        out.append(ema)
    return out

