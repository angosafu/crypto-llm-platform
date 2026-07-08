from day_mode.alpha.expansion import analyze_expansion
from day_mode.alpha.reversal import analyze_reversal


def _mk_candle(o, h, l, c, v):
    return {"open": o, "high": h, "low": l, "close": c, "volume": v}


def _base_cfg():
    return {
        "ALPHA_ENABLED": True,
        "ALPHA_EXPANSION_ENABLED": True,
        "ALPHA_REVERSAL_ENABLED": True,
        "ALPHA_REVERSAL_ALLOWLIST": ["BTCUSDT", "ETHUSDT"],
        "ALPHA_DEBUG_LOOSEN": False,
        "ALPHA_SQUEEZE_ATR_RATIO": 0.80,
        "ALPHA_EXPANSION_RANGE_MULT": 1.80,
        "ALPHA_RVOL_MULT": 1.50,
        "ALPHA_BREAKOUT_LOOKBACK": 20,
        "ALPHA_ENTRY_RETRACEMENT_EXPANSION": 0.25,
        "ALPHA_ADX_REVERSAL_MAX": 20.0,
        "ALPHA_SWEEP_LOOKBACK": 20,
        "ALPHA_REJECTION_RATIO": 0.50,
        "ALPHA_REVERSAL_RVOL_MULT": 1.40,
        "ALPHA_ENTRY_RETRACEMENT_REVERSAL": 0.15,
        "ALPHA_SL_ATR_MULT_EXPANSION": 1.20,
        "ALPHA_TP1_RR_EXPANSION": 1.50,
        "ALPHA_TP1_RR_REVERSAL": 1.20,
    }


def test_alpha_expansion_emite_signal_pass():
    cfg = _base_cfg()

    candles_5m = []
    # Candles 1-30: Gradual Up (from 90 to 96)
    base = 90.0
    for i in range(30):
        candles_5m.append(_mk_candle(base, base+0.8, base-0.2, base+0.2, 100.0))
        base += 0.2

    # Candles 31-49: Strong Squeeze / Base down to drop RSI
    squeeze_base = base
    for i in range(19):
        squeeze_base -= 0.2
        candles_5m.append(_mk_candle(squeeze_base+0.2, squeeze_base+0.3, squeeze_base, squeeze_base, 50.0))

    # Breakout Candle 50
    close_val = 97.0 # Break well above max high (96.6)
    candles_5m.append(_mk_candle(squeeze_base, close_val+0.5, squeeze_base-0.1, close_val, 400.0))

    res = analyze_expansion("BTCUSDT", candles_5m, candles_5m, adx_15m=18.0, cfg=cfg)

    assert res is not None
    assert res["ok"] is True
    assert res["signal_type"] == "ENTRY_LONG"
    assert res["meta"]["threshold_hit"] == "PASS_MOMENTUM_BYPASS"
    assert res["ok"] is True
    assert res["signal_type"] == "ENTRY_LONG"
    assert res["meta"]["threshold_hit"] == "PASS_MOMENTUM_BYPASS"


def test_alpha_reversal_emite_signal_pass():
    cfg = _base_cfg()

    candles_5m = []
    # Needs to be a downtrend so RSI goes below 45
    base = 110.0
    for _ in range(49):
        base -= 0.2
        candles_5m.append(_mk_candle(base, base+0.4, base-0.4, base-0.2, 100.0))

    # Sweep de mínimos + vela alcista con rechazo y rvol alto
    candles_5m.append(_mk_candle(base, base+1.1, base-1.5, base+0.9, 300.0))

    res = analyze_reversal("BTCUSDT", candles_5m, candles_5m, adx_15m=10.0, cfg=cfg)

    assert res is not None
    assert res["ok"] is True
    assert res["signal_type"] == "ENTRY_LONG"
    assert res["meta"]["threshold_hit"] == "PASS"
    assert res["ok"] is True
    assert res["signal_type"] == "ENTRY_LONG"
    assert res["meta"]["threshold_hit"] == "PASS"


def test_alpha_reversal_respeta_allowlist():
    cfg = _base_cfg()

    candles_5m = []
    for _ in range(50):
        candles_5m.append(_mk_candle(100.0, 100.4, 99.6, 100.0, 100.0))

    res = analyze_reversal("SOLUSDT", candles_5m, candles_5m, adx_15m=10.0, cfg=cfg)

    assert res is None
