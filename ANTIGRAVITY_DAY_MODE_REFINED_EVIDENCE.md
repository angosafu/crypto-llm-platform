# ANTIGRAVITY DAY MODE REFINED EVIDENCE
**Date:** 2026-02-10
**Status:** VALIDATED & READY

## 1. Summary of Refinements (Revisión Completa)

Required changes have been implemented to ensure strict consistency, single source of truth, and robust execution.

### ✅ Step 1: Configuration (config.py)
- **Single Source of Truth:** Removed all duplicate blocks. Consolidated `DAY_CONFIG`, `BTC_DAY_CONFIG`.
- **Explicit ADX Constants:** Added `DAY_ADX_SPLIT_MIN`, `DAY_SPLIT_STRONG`, etc.
- **Unified Global Settings:** `DAY_TP_MODE`, `filter_tf`, `exec_tf` are now strictly defined here.

### ✅ Step 2: Risk Logic (risk.py)
- **Key Normalization:** Updated to use `rr_ratio_tp1` / `rr_ratio_tp2` matching config.
- **Variable Naming:** Standardized to `rr_tp1` / `rr_tp2` within calculation logic as requested.
- **Strict ADX Regime:** Implemented `ADX >= 30` (Split) vs `ADX < 30` (TP1-Only).
- **Hard Guarantee:** Automatic fallback to TP1-Only if TP2 offers no profit (<= Entry).
- **Output:** Returns `split_enabled` and `split_ratios` for processor.

### ✅ Step 3: Processor & Filters (processor.py / filters.py)
- **Config Injection:** `processor.py` now builds effective config and passes it to all filters.
- **Filter Signatures:** `check_timing_filters` updated to accept `atr_5m` explicitly.
- **Simplified Flow:** `process_day_signal` now strictly delegates regime/split logic to `risk.py`.

### ✅ Step 4: Execution & Persistence (okx_client.py / worker_bot.py)
- **Structured Return:** `execute_split_order` returns `{status, order_a, order_b}`.
- **Persistence:** `worker_bot.py` persists `okx_order_id_b` based on the structured response.
- **Clean Logic:** Removed local `CONFIG` lookups in worker execution block.

## 2. Validation Results (Local Tests)

A specific verification script `tests/verify_refined_day_mode.py` was created and executed.

### 2.1 Corrections Post-Review
- **Fixed:** Added missing `sl_buffer_atr` to `DAY_CONFIG` in `config.py`.
- **Improved:** Updated `processor.py` to use explicit keyword arguments (kwargs) for all filter calls.
- **Aligned:** Updated `risk.py` to use expected variable names `rr_tp1`/`rr_tp2` linked to correct config keys.
- **Verified:** New test case `test_sl_buffer_config` passes.

### 2.2 Corrections Post-Review (Critical Rule)
- **Enforced:** If `DAY_TP_MODE == "TP1_PARTIAL_TP2"`, `tp2_price` must be valid.
- **Auto-Fix:** If `rr_tp2 <= rr_tp1` in split mode, system forces `rr_tp2 = rr_tp1 + 0.8`.
- **Verified:** New test case `test_tp2_strict_enforcement` passes.

### Test Cases Run:
1.  **Regime Strong (ADX 35):**
    *   Result: `TP1_PARTIAL_TP2` Mode.
    *   Split Ratios: `(0.7, 0.3)`.
    *   Status: **PASSED**
2.  **Regime Mid (ADX 25):**
    *   Result: `TP1_ONLY` Mode (Explicitly disabled split).
    *   Status: **PASSED**
3.  **Regime Weak (ADX 15):**
    *   Result: `TP1_ONLY`.
    *   Status: **PASSED**
4.  **Risk Logic SafeGuard (Updated):**
    *   Input: `RR_TP2 = 0.0`.
    *   Result: `split_enabled = True` (Auto-correction applied).
    *   Status: **PASSED**
5.  **Config Injection (SL Buffer):**
    *   Input: Custom `sl_buffer_atr`.
    *   Result: `calculate_dynamic_sl_tp` uses correct buffer.
    *   Status: **PASSED**
6.  **Strict TP2 Enforcement:**
    *   Input: `rr_tp2 < rr_tp1`.
    *   Result: Forces `rr_tp2 = rr_tp1 + 0.8`.
    *   Status: **PASSED**

### 2.3 Configuration Audit (RR Ratios)
- **Verified:** `backend/app/config.py` contains the requested recommended values.
    - **Alts (DAY_CONFIG):** `rr_ratio_tp1` = 1.4, `rr_ratio_tp2` = 2.6
    - **BTC (BTC_DAY_CONFIG):** `rr_ratio_tp1` = 1.8, `rr_ratio_tp2` = 3.0
- **Logic Check:** `processor.py` does NOT override these values (RR_REGIMES are imported but unused). `risk.py` correctly falls back to these config values.

### 2.4 Persistence Audit (Split Orders)
- **Schema Check:** Validated `signal_performance` table contains `okx_order_id` and `okx_order_id_b` columns (Migration script confirmed).
- **Worker Logic:** `worker_bot.py` correctly extracts both IDs from `okx_client` response and executes the UPDATE statement to persist them.
- **Client Logic:** `okx_client.py` returns structured response with `order_a` and `order_b` objects, ensuring IDs are available for the worker.

## 3. Deployment Instructions

The system is now fully consistent.

1.  **Restart Worker:** To load the new `config.py`.
2.  **Monitor Logs:** Look for `⚡ DAY_MODE: Engaging SPLIT ENTRY` or `TP1_ONLY` messages.
3.  **Database:** Ensure `okx_order_id_b` column exists (Verified).

---
**Signed:** Antigravity Agent
