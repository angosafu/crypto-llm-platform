from __future__ import annotations

from backend.app.routers.settings import (
    _normalize_day_symbol_overrides,
    _normalize_important_payload,
    _snapshot_important_from_exec,
)


def test_normalize_day_symbol_overrides_sanitizes_and_normalizes_symbols():
    raw = {
        "btc": {
            "pullback_soft_override_max_ratio": 1.24,
            "drop_me": object(),
        },
        "ETH-USDT-SWAP": {
            "ema200_near_override_adx_floor": 13.9,
        },
        "XRPUSDT": "invalid",
        "": {"ignored": True},
    }

    out = _normalize_day_symbol_overrides(raw)

    assert "BTCUSDT" in out
    assert out["BTCUSDT"]["pullback_soft_override_max_ratio"] == 1.24
    assert "drop_me" not in out["BTCUSDT"]
    assert "ETHUSDT" in out
    assert out["ETHUSDT"]["ema200_near_override_adx_floor"] == 13.9
    assert "XRPUSDT" not in out


def test_snapshot_includes_day_symbol_overrides():
    exec_cfg = {
        "ROLLOUT_STAGE": "FULL",
        "DAY_SYMBOL_OVERRIDES": {
            "sol": {
                "pullback_soft_override_size_multiplier": 0.68,
            }
        },
    }
    snap = _snapshot_important_from_exec(exec_cfg)

    assert "DAY_SYMBOL_OVERRIDES" in snap
    assert snap["DAY_SYMBOL_OVERRIDES"] == {
        "SOLUSDT": {"pullback_soft_override_size_multiplier": 0.68}
    }


def test_normalize_important_payload_accepts_day_symbol_overrides():
    payload = {
        "ROLLOUT_STAGE": "CANARY_3",
        "DAY_SYMBOL_OVERRIDES": {
            "ethusdt": {
                "pullback_soft_override_max_ratio": 1.20,
                "pullback_soft_override_max_excess_pct": 0.0005,
            },
            "invalid": "not_a_dict",
        },
    }

    out = _normalize_important_payload(payload)

    assert out["ROLLOUT_STAGE"] == "CANARY_3"
    assert out["DAY_SYMBOL_OVERRIDES"] == {
        "ETHUSDT": {
            "pullback_soft_override_max_ratio": 1.20,
            "pullback_soft_override_max_excess_pct": 0.0005,
        }
    }
