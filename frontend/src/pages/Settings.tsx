import { useEffect, useState } from "react";
import {
  applyImportantSettings,
  getImportantSettings,
  getSettings,
  saveImportantSettings,
  updateDayMode,
  updateMlActiveMode,
} from "../api";

type ImportantExec = {
  ROLLOUT_STAGE: "FULL" | "SHADOW" | "CANARY_1" | "CANARY_3";
  ROLLOUT_CANARY_1_SYMBOLS: string[];
  ROLLOUT_CANARY_3_SYMBOLS: string[];
  ROLLOUT_ENFORCE_DAY_MODE: boolean;
  ROLLOUT_ENFORCE_SWING_MODE: boolean;
  GUARDRAIL_ENABLED: boolean;
  GUARDRAIL_LOOKBACK_TRADES: number;
  GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK: number;
  GUARDRAIL_MIN_TRADES: number;
  ALLOW_SUB80_EXECUTION: boolean;
  ALLOW_SUB80_SYMBOLS: string[];
  ROLLOUT_AUTO_GUARD_ENABLED: boolean;
  ROLLOUT_AUTO_GUARD_LOOKBACK: number;
  ROLLOUT_AUTO_GUARD_MAX_SL: number;
  ROLLOUT_AUTO_GUARD_MIN_TRADES: number;
  ROLLOUT_AUTO_GUARD_WINDOW_HOURS: number;
  DAY_SYMBOL_OVERRIDES: Record<string, Record<string, unknown>>;
  EXEC_MIN_SL_PCT: number;
};

const TOOLTIP_TEXTS: Record<string, string> = {
  DAY_MODE:
    "Activa o desactiva el flujo de DAY_MODE. ON: evalua estructura y solo ejecuta si pasa filtros. OFF: no procesa DAY_MODE. Default: OFF.",
  ROLLOUT_STAGE:
    "Define el alcance de ejecucion. FULL: todos los simbolos activos. SHADOW: evalua sin ejecutar. CANARY_1/CANARY_3: ejecuta solo en listas canary. Default: FULL.",
  ROLLOUT_CANARY_1_SYMBOLS:
    "Lista de simbolos para CANARY_1, separados por coma. Ejemplo: BTCUSDT. Default: BTCUSDT.",
  ROLLOUT_CANARY_3_SYMBOLS:
    "Lista de simbolos para CANARY_3, separados por coma. Ejemplo: BTCUSDT, ETHUSDT, SOLUSDT. Default: BTCUSDT, ETHUSDT, SOLUSDT.",
  ROLLOUT_ENFORCE_DAY_MODE:
    "Si esta activo, aplica reglas de ejecucion del flujo DAY_MODE antes de enviar orden. Default: ON.",
  ROLLOUT_ENFORCE_SWING_MODE:
    "Si esta activo, aplica reglas de ejecucion del flujo SWING_MODE antes de enviar orden. Default: ON.",
  GUARDRAIL_ENABLED:
    "Activa bloqueo por perdidas recientes (SL_HIT) para evitar sobre-operar en mala racha. Default: ON.",
  GUARDRAIL_LOOKBACK_TRADES:
    "Cantidad de trades recientes a revisar para calcular el guardrail. Entero >= 1. Default: 6.",
  GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK:
    "Numero maximo de SL_HIT permitidos dentro del lookback antes de bloquear nuevas entradas. Entero >= 1. Default: 5.",
  GUARDRAIL_MIN_TRADES:
    "Minimo de trades historicos necesarios para que el guardrail entre en efecto. Entero >= 1. Default: 4.",
  ALLOW_SUB80_EXECUTION:
    "Permite ejecutar señales con confianza menor a 80% solo para simbolos autorizados. Uso experimental. Default: OFF.",
  ALLOW_SUB80_SYMBOLS:
    "Simbolos autorizados para ejecucion sub80 cuando ALLOW_SUB80_EXECUTION esta en ON. Formato CSV. Default: BTCUSDT.",
  ROLLOUT_AUTO_GUARD_ENABLED:
    "Activa una proteccion por desempeño real reciente. Si un simbolo/lane acumula demasiados SL, bloquea temporalmente su ejecucion live. Default: ON.",
  ROLLOUT_AUTO_GUARD_LOOKBACK:
    "Cantidad de trades ejecutados (con orden real) que se revisan para decidir si bloquear por desempeño. Default: 6.",
  ROLLOUT_AUTO_GUARD_MAX_SL:
    "Numero maximo de SL_HIT permitidos dentro del lookback antes de activar bloqueo automatico. Default: 4.",
  ROLLOUT_AUTO_GUARD_MIN_TRADES:
    "Minimo de trades en ventana para que el auto-guard pueda activarse. Evita bloquear con muestra demasiado chica. Default: 4.",
  ROLLOUT_AUTO_GUARD_WINDOW_HOURS:
    "Ventana temporal en horas para evaluar resultados recientes del simbolo/lane. Default: 24.",
  DAY_SYMBOL_OVERRIDES:
    "Overrides por simbolo para tuning fino de DAY_MODE. Debe ser JSON objeto (clave=symbol, valor=config). Usa 'min_sl_distance_pct' para el piso del SL. Ej: 0.025 para SUI. Default: 18 simbolos activos con perfiles P1/P2/P3.",
  EXEC_MIN_SL_PCT:
    "Piso Mínimo de Stop-Loss (Global). Porcentaje de la entrada que actúa como freno absoluto en DAY_MODE si la volatilidad es muy baja. Ejemplo: 0.015 equivale al 1.5%.",
};

function Hint({ text }: { text: string }) {
  const [open, setOpen] = useState(false);

  return (
    <span
      style={{
        position: "relative",
        display: "inline-flex",
        alignItems: "center",
      }}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        aria-label={text}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onClick={() => setOpen((prev) => !prev)}
        style={{
          display: "inline-flex",
          alignItems: "center",
          justifyContent: "center",
          width: 17,
          height: 17,
          borderRadius: "50%",
          border: "1px solid #b8c5db",
          color: "#36598d",
          background: "#f2f7ff",
          fontSize: 11,
          fontWeight: 700,
          cursor: "help",
          userSelect: "none",
          padding: 0,
          lineHeight: 1,
        }}
      >
        ?
      </button>

      {open ? (
        <span
          role="tooltip"
          style={{
            position: "absolute",
            top: "calc(100% + 8px)",
            left: "50%",
            transform: "translateX(-50%)",
            zIndex: 40,
            minWidth: 220,
            maxWidth: 340,
            padding: "8px 10px",
            borderRadius: 8,
            background: "#1f2d40",
            color: "#ffffff",
            fontSize: 12,
            fontWeight: 500,
            lineHeight: 1.35,
            boxShadow: "0 8px 18px rgba(0, 0, 0, 0.22)",
            whiteSpace: "normal",
          }}
        >
          {text}
        </span>
      ) : null}
    </span>
  );
}

function LabelWithHint({ text, hint }: { text: string; hint: string }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
      <span>{text}</span>
      <Hint text={hint} />
    </span>
  );
}

const defaultForm: ImportantExec = {
  ROLLOUT_STAGE: "FULL",
  ROLLOUT_CANARY_1_SYMBOLS: ["BTCUSDT"],
  ROLLOUT_CANARY_3_SYMBOLS: ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
  ROLLOUT_ENFORCE_DAY_MODE: true,
  ROLLOUT_ENFORCE_SWING_MODE: true,
  GUARDRAIL_ENABLED: true,
  GUARDRAIL_LOOKBACK_TRADES: 6,
  GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK: 5,
  GUARDRAIL_MIN_TRADES: 4,
  ALLOW_SUB80_EXECUTION: false,
  ALLOW_SUB80_SYMBOLS: ["BTCUSDT"],
  ROLLOUT_AUTO_GUARD_ENABLED: true,
  ROLLOUT_AUTO_GUARD_LOOKBACK: 6,
  ROLLOUT_AUTO_GUARD_MAX_SL: 4,
  ROLLOUT_AUTO_GUARD_MIN_TRADES: 4,
  ROLLOUT_AUTO_GUARD_WINDOW_HOURS: 24,
  EXEC_MIN_SL_PCT: 0.015,
  DAY_SYMBOL_OVERRIDES: {
    BTCUSDT: {
      min_sl_distance_pct: 0.015,
      pullback_soft_override_max_ratio: 1.24,
      pullback_soft_override_max_excess_pct: 0.0007,
      pullback_soft_override_size_multiplier: 0.7,
      ema200_near_override_adx_floor: 13.6,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 24,
      vwap_secondary_tolerance_pct: 0.00045,
    },
    ETHUSDT: {
      pullback_soft_override_max_ratio: 1.2,
      pullback_soft_override_max_excess_pct: 0.0005,
      pullback_soft_override_size_multiplier: 0.66,
      ema200_near_override_adx_floor: 13.9,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 24,
      vwap_secondary_tolerance_pct: 0.0004,
    },
    SOLUSDT: {
      pullback_soft_override_max_ratio: 1.22,
      pullback_soft_override_max_excess_pct: 0.00055,
      pullback_soft_override_size_multiplier: 0.68,
      ema200_near_override_adx_floor: 13.8,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 24,
      vwap_secondary_tolerance_pct: 0.00042,
    },
    BNBUSDT: {
      pullback_soft_override_max_ratio: 1.21,
      pullback_soft_override_max_excess_pct: 0.00058,
      pullback_soft_override_size_multiplier: 0.67,
      ema200_near_override_adx_floor: 13.8,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 24,
      vwap_secondary_tolerance_pct: 0.00048,
    },
    XRPUSDT: {
      pullback_soft_override_max_ratio: 1.21,
      pullback_soft_override_max_excess_pct: 0.0006,
      pullback_soft_override_size_multiplier: 0.66,
      ema200_near_override_adx_floor: 13.9,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 24,
      vwap_secondary_tolerance_pct: 0.0005,
    },
    ADAUSDT: {
      pullback_soft_override_max_ratio: 1.2,
      pullback_soft_override_max_excess_pct: 0.00062,
      pullback_soft_override_size_multiplier: 0.65,
      ema200_near_override_adx_floor: 14.0,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 24,
      vwap_secondary_tolerance_pct: 0.00052,
    },
    DOGEUSDT: {
      pullback_soft_override_max_ratio: 1.2,
      pullback_soft_override_max_excess_pct: 0.00064,
      pullback_soft_override_size_multiplier: 0.65,
      ema200_near_override_adx_floor: 14.0,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 24,
      vwap_secondary_tolerance_pct: 0.00055,
    },
    TRXUSDT: {
      pullback_soft_override_max_ratio: 1.2,
      pullback_soft_override_max_excess_pct: 0.00062,
      pullback_soft_override_size_multiplier: 0.65,
      ema200_near_override_adx_floor: 14.0,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 24,
      vwap_secondary_tolerance_pct: 0.00054,
    },
    AVAXUSDT: {
      pullback_soft_override_max_ratio: 1.19,
      pullback_soft_override_max_excess_pct: 0.00068,
      pullback_soft_override_size_multiplier: 0.62,
      ema200_near_override_adx_floor: 14.2,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 30,
      vwap_secondary_tolerance_pct: 0.00068,
    },
    LINKUSDT: {
      pullback_soft_override_max_ratio: 1.19,
      pullback_soft_override_max_excess_pct: 0.0007,
      pullback_soft_override_size_multiplier: 0.62,
      ema200_near_override_adx_floor: 14.2,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 30,
      vwap_secondary_tolerance_pct: 0.0007,
    },
    INJUSDT: {
      pullback_soft_override_max_ratio: 1.18,
      pullback_soft_override_max_excess_pct: 0.00074,
      pullback_soft_override_size_multiplier: 0.6,
      ema200_near_override_adx_floor: 14.4,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 30,
      vwap_secondary_tolerance_pct: 0.00075,
    },
    SUIUSDT: {
      pullback_soft_override_max_ratio: 1.18,
      pullback_soft_override_max_excess_pct: 0.00076,
      pullback_soft_override_size_multiplier: 0.6,
      ema200_near_override_adx_floor: 14.4,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 30,
      vwap_secondary_tolerance_pct: 0.00078,
    },
    NEARUSDT: {
      pullback_soft_override_max_ratio: 1.18,
      pullback_soft_override_max_excess_pct: 0.00078,
      pullback_soft_override_size_multiplier: 0.6,
      ema200_near_override_adx_floor: 14.5,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 30,
      vwap_secondary_tolerance_pct: 0.0008,
    },
    XLMUSDT: {
      pullback_soft_override_max_ratio: 1.18,
      pullback_soft_override_max_excess_pct: 0.0008,
      pullback_soft_override_size_multiplier: 0.59,
      ema200_near_override_adx_floor: 14.5,
      dual_vwap_mode: "LIVE",
      vwap_secondary_window: 30,
      vwap_secondary_tolerance_pct: 0.00082,
    },
    SHIBUSDT: {
      pullback_soft_override_max_ratio: 1.16,
      pullback_soft_override_max_excess_pct: 0.00095,
      pullback_soft_override_size_multiplier: 0.55,
      ema200_near_override_adx_floor: 14.8,
      dual_vwap_mode: "SHADOW",
      vwap_secondary_window: 36,
      vwap_secondary_tolerance_pct: 0.0011,
    },
    PEPEUSDT: {
      pullback_soft_override_max_ratio: 1.16,
      pullback_soft_override_max_excess_pct: 0.00095,
      pullback_soft_override_size_multiplier: 0.55,
      ema200_near_override_adx_floor: 14.8,
      dual_vwap_mode: "SHADOW",
      vwap_secondary_window: 36,
      vwap_secondary_tolerance_pct: 0.0011,
    },
    BIGTIMEUSDT: {
      pullback_soft_override_max_ratio: 1.17,
      pullback_soft_override_max_excess_pct: 0.0009,
      pullback_soft_override_size_multiplier: 0.56,
      ema200_near_override_adx_floor: 14.7,
      dual_vwap_mode: "SHADOW",
      vwap_secondary_window: 36,
      vwap_secondary_tolerance_pct: 0.001,
    },
    WUSDT: {
      pullback_soft_override_max_ratio: 1.17,
      pullback_soft_override_max_excess_pct: 0.0009,
      pullback_soft_override_size_multiplier: 0.56,
      ema200_near_override_adx_floor: 14.7,
      dual_vwap_mode: "SHADOW",
      vwap_secondary_window: 36,
      vwap_secondary_tolerance_pct: 0.001,
    },
  },
};

function toSymbolList(raw: string): string[] {
  const items = raw
    .split(",")
    .map((x) => x.trim().toUpperCase())
    .filter((x) => x.length > 0);
  return Array.from(new Set(items));
}

export default function Settings() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [applying, setApplying] = useState(false);
  const [dayMode, setDayMode] = useState(false);
  const [mlActiveMode, setMlActiveMode] = useState(false);
  const [form, setForm] = useState<ImportantExec>(defaultForm);
  const [canary1Text, setCanary1Text] = useState(defaultForm.ROLLOUT_CANARY_1_SYMBOLS.join(", "));
  const [canary3Text, setCanary3Text] = useState(defaultForm.ROLLOUT_CANARY_3_SYMBOLS.join(", "));
  const [sub80Text, setSub80Text] = useState(defaultForm.ALLOW_SUB80_SYMBOLS.join(", "));
  const [daySymbolOverridesText, setDaySymbolOverridesText] = useState(
    JSON.stringify(defaultForm.DAY_SYMBOL_OVERRIDES, null, 2)
  );
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const buildPayload = (): ImportantExec | null => {
    let parsedOverrides: Record<string, Record<string, unknown>> = {};
    const trimmed = daySymbolOverridesText.trim();
    if (trimmed.length > 0) {
      try {
        const parsed = JSON.parse(trimmed);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          setError("DAY_SYMBOL_OVERRIDES debe ser un JSON objeto.");
          return null;
        }
        parsedOverrides = parsed as Record<string, Record<string, unknown>>;
      } catch {
        setError("DAY_SYMBOL_OVERRIDES no es JSON válido.");
        return null;
      }
    }

    return {
      ...form,
      ROLLOUT_CANARY_1_SYMBOLS: toSymbolList(canary1Text),
      ROLLOUT_CANARY_3_SYMBOLS: toSymbolList(canary3Text),
      ALLOW_SUB80_SYMBOLS: toSymbolList(sub80Text),
      DAY_SYMBOL_OVERRIDES: parsedOverrides,
    };
  };

  const loadAll = async () => {
    setLoading(true);
    setError("");
    try {
      const [settingsRes, importantRes] = await Promise.all([getSettings(), getImportantSettings()]);
      const day = Boolean(settingsRes?.data?.day_mode);
      const mlMode = Boolean(settingsRes?.data?.ml_active_mode);
      setDayMode(day);
      setMlActiveMode(mlMode);

      const effective = importantRes?.data?.effective || defaultForm;
      setForm({
        ...defaultForm,
        ...effective,
      });
      setCanary1Text((effective.ROLLOUT_CANARY_1_SYMBOLS || defaultForm.ROLLOUT_CANARY_1_SYMBOLS).join(", "));
      setCanary3Text((effective.ROLLOUT_CANARY_3_SYMBOLS || defaultForm.ROLLOUT_CANARY_3_SYMBOLS).join(", "));
      setSub80Text((effective.ALLOW_SUB80_SYMBOLS || defaultForm.ALLOW_SUB80_SYMBOLS).join(", "));
      setDaySymbolOverridesText(
        JSON.stringify(
          effective.DAY_SYMBOL_OVERRIDES || defaultForm.DAY_SYMBOL_OVERRIDES,
          null,
          2
        )
      );
    } catch (e: any) {
      setError(e?.response?.data?.detail || "No se pudo cargar configuración.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleDayModeToggle = async () => {
    const next = !dayMode;
    try {
      await updateDayMode(next);
      setDayMode(next);
      setMessage(`DAY_MODE actualizado a ${next ? "ON" : "OFF"}.`);
    } catch (e: any) {
      setError(e?.response?.data?.detail || "No se pudo actualizar DAY_MODE.");
    }
  };

  const handleMlModeToggle = async () => {
    const next = !mlActiveMode;
    try {
      await updateMlActiveMode(next);
      setMlActiveMode(next);
      setMessage(`IA Predictiva (Modo Activo) configurada en ${next ? "ON" : "OFF"}.`);
    } catch (e: any) {
      setError(e?.response?.data?.detail || "No se pudo actualizar ML_ACTIVE_MODE.");
    }
  };

  const handleSaveOnly = async () => {
    setSaving(true);
    setError("");
    setMessage("");
    const payload = buildPayload();
    if (!payload) {
      setSaving(false);
      return;
    }
    try {
      const res = await saveImportantSettings(payload);
      setMessage(res?.data?.message || "Configuración guardada.");
    } catch (e: any) {
      setError(e?.response?.data?.detail || "No se pudo guardar configuración.");
    } finally {
      setSaving(false);
    }
  };

  const handleSaveAndApply = async () => {
    setApplying(true);
    setError("");
    setMessage("");
    const payload = buildPayload();
    if (!payload) {
      setApplying(false);
      return;
    }
    try {
      const res = await applyImportantSettings(payload, true);
      const msg = res?.data?.message || "Configuración aplicada. Reinicio lanzado.";
      setMessage(`${msg} Espera 20-40s y valida /health /system/status.`);
    } catch (e: any) {
      setError(e?.response?.data?.detail || "No se pudo aplicar configuración con reinicio.");
    } finally {
      setApplying(false);
    }
  };

  if (loading) {
    return <div style={{ padding: 16 }}>Cargando configuración...</div>;
  }

  return (
    <div style={{ maxWidth: 980, margin: "0 auto", padding: 16 }}>
      <h1 style={{ marginBottom: 8 }}>Configuración Operativa</h1>
      <p style={{ marginTop: 0, color: "#54607a" }}>
        F5: panel de parámetros críticos. “Guardar y Aplicar” ejecuta STOP_APP + START_APP.
      </p>

      {message ? (
        <div style={{ background: "#edf8ed", color: "#1a5f1a", border: "1px solid #b8e0b8", padding: 10, borderRadius: 8, marginBottom: 12 }}>
          {message}
        </div>
      ) : null}
      {error ? (
        <div style={{ background: "#fff1f1", color: "#9d1c1c", border: "1px solid #f0b8b8", padding: 10, borderRadius: 8, marginBottom: 12 }}>
          {error}
        </div>
      ) : null}

      <div style={{ border: "1px solid #d9e0ea", borderRadius: 10, padding: 14, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>DAY_MODE</h3>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <LabelWithHint text="Estado" hint={TOOLTIP_TEXTS.DAY_MODE} />
          <strong style={{ color: dayMode ? "#1b5e20" : "#6f1d1b" }}>{dayMode ? "ON" : "OFF"}</strong>
          <button
            onClick={handleDayModeToggle}
            style={{ border: "1px solid #c7d2e2", background: "#f8fbff", borderRadius: 8, padding: "8px 12px", cursor: "pointer" }}
          >
            Cambiar DAY_MODE
          </button>
        </div>
      </div>
      
      <div style={{ border: "2px solid #3b82f6", borderRadius: 10, padding: 14, marginBottom: 16, background: "#f0fdf4" }}>
        <h3 style={{ marginTop: 0, color: "#1d4ed8" }}>🤖 IA Predictiva (Machine Learning)</h3>
        <p style={{ marginTop: 0, fontSize: "0.9rem", color: "#334155" }}>
          Activa o desactiva la autoridad de la Inteligencia Artificial para bloquear operaciones con baja probabilidad estadística.
        </p>
        <div style={{ display: "flex", alignItems: "center", gap: 12, marginTop: 12 }}>
          <LabelWithHint text="Bloqueo Automático" hint="Si se activa, el bot abortará silenciosamente operaciones donde el modelo RandomForest asigne probabilidad de TP_HIT < 50%" />
          <strong style={{ color: mlActiveMode ? "#1b5e20" : "#6f1d1b", fontSize: "1.2rem" }}>
            {mlActiveMode ? "🔥 ON (Activo)" : "🛡️ OFF (Modo Sombra)"}
          </strong>
          <button
            onClick={handleMlModeToggle}
            style={{ border: "1px solid #2563eb", background: "#3b82f6", color: "white", fontWeight: "bold", borderRadius: 8, padding: "8px 16px", cursor: "pointer", marginLeft: 16 }}
          >
            {mlActiveMode ? "Apagar IA" : "Activar IA"}
          </button>
        </div>
      </div>

      <div style={{ border: "1px solid #d9e0ea", borderRadius: 10, padding: 14, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>Rollout</h3>
        <div style={{ display: "grid", gridTemplateColumns: "220px 1fr", gap: 10, alignItems: "center" }}>
          <label>
            <LabelWithHint text="ROLLOUT_STAGE" hint={TOOLTIP_TEXTS.ROLLOUT_STAGE} />
          </label>
          <select
            value={form.ROLLOUT_STAGE}
            onChange={(e) => setForm({ ...form, ROLLOUT_STAGE: e.target.value as ImportantExec["ROLLOUT_STAGE"] })}
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2" }}
          >
            <option value="FULL">FULL</option>
            <option value="SHADOW">SHADOW</option>
            <option value="CANARY_1">CANARY_1</option>
            <option value="CANARY_3">CANARY_3</option>
          </select>

          <label>
            <LabelWithHint text="ROLLOUT_CANARY_1_SYMBOLS" hint={TOOLTIP_TEXTS.ROLLOUT_CANARY_1_SYMBOLS} />
          </label>
          <input
            value={canary1Text}
            onChange={(e) => setCanary1Text(e.target.value)}
            placeholder="BTCUSDT"
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2" }}
          />

          <label>
            <LabelWithHint text="ROLLOUT_CANARY_3_SYMBOLS" hint={TOOLTIP_TEXTS.ROLLOUT_CANARY_3_SYMBOLS} />
          </label>
          <input
            value={canary3Text}
            onChange={(e) => setCanary3Text(e.target.value)}
            placeholder="BTCUSDT, ETHUSDT, SOLUSDT"
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2" }}
          />
        </div>

        <div style={{ display: "flex", gap: 18, marginTop: 12 }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <input
              type="checkbox"
              checked={form.ROLLOUT_ENFORCE_DAY_MODE}
              onChange={(e) => setForm({ ...form, ROLLOUT_ENFORCE_DAY_MODE: e.target.checked })}
            />
            <LabelWithHint text="ROLLOUT_ENFORCE_DAY_MODE" hint={TOOLTIP_TEXTS.ROLLOUT_ENFORCE_DAY_MODE} />
          </div>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <input
              type="checkbox"
              checked={form.ROLLOUT_ENFORCE_SWING_MODE}
              onChange={(e) => setForm({ ...form, ROLLOUT_ENFORCE_SWING_MODE: e.target.checked })}
            />
            <LabelWithHint text="ROLLOUT_ENFORCE_SWING_MODE" hint={TOOLTIP_TEXTS.ROLLOUT_ENFORCE_SWING_MODE} />
          </div>
        </div>
      </div>

      <div style={{ border: "1px solid #d9e0ea", borderRadius: 10, padding: 14, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>Guardrails y Sub80</h3>
        <div style={{ display: "grid", gridTemplateColumns: "220px 1fr", gap: 10, alignItems: "center" }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <input
              type="checkbox"
              checked={form.GUARDRAIL_ENABLED}
              onChange={(e) => setForm({ ...form, GUARDRAIL_ENABLED: e.target.checked })}
            />
            <LabelWithHint text="GUARDRAIL_ENABLED" hint={TOOLTIP_TEXTS.GUARDRAIL_ENABLED} />
          </div>
          <span />

          <label>
            <LabelWithHint text="GUARDRAIL_LOOKBACK_TRADES" hint={TOOLTIP_TEXTS.GUARDRAIL_LOOKBACK_TRADES} />
          </label>
          <input
            type="number"
            min={1}
            value={form.GUARDRAIL_LOOKBACK_TRADES}
            onChange={(e) =>
              setForm({
                ...form,
                GUARDRAIL_LOOKBACK_TRADES: Number(e.target.value || 1),
              })
            }
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2", maxWidth: 180 }}
          />

          <label>
            <LabelWithHint text="GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK" hint={TOOLTIP_TEXTS.GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK} />
          </label>
          <input
            type="number"
            min={1}
            value={form.GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK}
            onChange={(e) =>
              setForm({
                ...form,
                GUARDRAIL_MAX_SL_HIT_IN_LOOKBACK: Number(e.target.value || 1),
              })
            }
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2", maxWidth: 180 }}
          />

          <label>
            <LabelWithHint text="GUARDRAIL_MIN_TRADES" hint={TOOLTIP_TEXTS.GUARDRAIL_MIN_TRADES} />
          </label>
          <input
            type="number"
            min={1}
            value={form.GUARDRAIL_MIN_TRADES}
            onChange={(e) =>
              setForm({
                ...form,
                GUARDRAIL_MIN_TRADES: Number(e.target.value || 1),
              })
            }
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2", maxWidth: 180 }}
          />

          <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <input
              type="checkbox"
              checked={form.ALLOW_SUB80_EXECUTION}
              onChange={(e) => setForm({ ...form, ALLOW_SUB80_EXECUTION: e.target.checked })}
            />
            <LabelWithHint text="ALLOW_SUB80_EXECUTION" hint={TOOLTIP_TEXTS.ALLOW_SUB80_EXECUTION} />
          </div>
          <span />

          <label>
            <LabelWithHint text="ALLOW_SUB80_SYMBOLS" hint={TOOLTIP_TEXTS.ALLOW_SUB80_SYMBOLS} />
          </label>
          <input
            value={sub80Text}
            onChange={(e) => setSub80Text(e.target.value)}
            placeholder="BTCUSDT"
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2" }}
          />
        </div>
      </div>

      <div style={{ border: "1px solid #d9e0ea", borderRadius: 10, padding: 14, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>Rollout Auto-Guard (F5)</h3>
        <div style={{ display: "grid", gridTemplateColumns: "220px 1fr", gap: 10, alignItems: "center" }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <input
              type="checkbox"
              checked={form.ROLLOUT_AUTO_GUARD_ENABLED}
              onChange={(e) => setForm({ ...form, ROLLOUT_AUTO_GUARD_ENABLED: e.target.checked })}
            />
            <LabelWithHint text="ROLLOUT_AUTO_GUARD_ENABLED" hint={TOOLTIP_TEXTS.ROLLOUT_AUTO_GUARD_ENABLED} />
          </div>
          <span />

          <label>
            <LabelWithHint text="ROLLOUT_AUTO_GUARD_LOOKBACK" hint={TOOLTIP_TEXTS.ROLLOUT_AUTO_GUARD_LOOKBACK} />
          </label>
          <input
            type="number"
            min={1}
            value={form.ROLLOUT_AUTO_GUARD_LOOKBACK}
            onChange={(e) =>
              setForm({
                ...form,
                ROLLOUT_AUTO_GUARD_LOOKBACK: Number(e.target.value || 1),
              })
            }
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2", maxWidth: 180 }}
          />

          <label>
            <LabelWithHint text="ROLLOUT_AUTO_GUARD_MAX_SL" hint={TOOLTIP_TEXTS.ROLLOUT_AUTO_GUARD_MAX_SL} />
          </label>
          <input
            type="number"
            min={1}
            value={form.ROLLOUT_AUTO_GUARD_MAX_SL}
            onChange={(e) =>
              setForm({
                ...form,
                ROLLOUT_AUTO_GUARD_MAX_SL: Number(e.target.value || 1),
              })
            }
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2", maxWidth: 180 }}
          />

          <label>
            <LabelWithHint text="ROLLOUT_AUTO_GUARD_MIN_TRADES" hint={TOOLTIP_TEXTS.ROLLOUT_AUTO_GUARD_MIN_TRADES} />
          </label>
          <input
            type="number"
            min={1}
            value={form.ROLLOUT_AUTO_GUARD_MIN_TRADES}
            onChange={(e) =>
              setForm({
                ...form,
                ROLLOUT_AUTO_GUARD_MIN_TRADES: Number(e.target.value || 1),
              })
            }
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2", maxWidth: 180 }}
          />

          <label>
            <LabelWithHint text="ROLLOUT_AUTO_GUARD_WINDOW_HOURS" hint={TOOLTIP_TEXTS.ROLLOUT_AUTO_GUARD_WINDOW_HOURS} />
          </label>
          <input
            type="number"
            min={1}
            value={form.ROLLOUT_AUTO_GUARD_WINDOW_HOURS}
            onChange={(e) =>
              setForm({
                ...form,
                ROLLOUT_AUTO_GUARD_WINDOW_HOURS: Number(e.target.value || 1),
              })
            }
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2", maxWidth: 180 }}
          />

          <label>
            <LabelWithHint text="Piso Mínimo de SL (%) Global" hint={TOOLTIP_TEXTS.EXEC_MIN_SL_PCT} />
          </label>
          <input
            type="number"
            min={0.001}
            step={0.001}
            value={form.EXEC_MIN_SL_PCT}
            onChange={(e) =>
              setForm({
                ...form,
                EXEC_MIN_SL_PCT: Number(e.target.value || 0.015),
              })
            }
            style={{ padding: 8, borderRadius: 8, border: "1px solid #c7d2e2", maxWidth: 180 }}
          />
        </div>
      </div>

      <div style={{ border: "1px solid #d9e0ea", borderRadius: 10, padding: 14, marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>DAY_MODE por Símbolo (F4/F5)</h3>
        
        {/* GLOSSARY CARD */}
        <div style={{ background: '#f8ffe6', border: '1px solid #d4edb2', padding: 12, borderRadius: 8, marginBottom: 16, fontSize: 12, color: '#3f5922' }}>
          <strong style={{ display: 'block', marginBottom: 6 }}>💡 Glosario de Parámetros Exclusivos por Moneda:</strong>
          <ul style={{ margin: 0, paddingLeft: 16, lineHeight: 1.4, opacity: 0.9 }}>
            <li><strong>min_sl_distance_pct:</strong> Freno de seguridad. El Stop-Loss jamás estará más cerca que este % (Ej: 0.025 = 2.5%).</li>
            <li><strong>day_min_exec_confidence:</strong> Confianza mínima requerida (Ej. 0.35 = 35%) para ejecutar entradas tempranas.</li>
            <li><strong>day_ema20_pullback_pct:</strong> Tolerancia de desvío (distancia) permitida hacia la EMA20.</li>
            <li><strong>pullback_soft_override_max_ratio:</strong> Multiplicador de tolerancia para estirar el límite de un pullback defensivo.</li>
            <li><strong>pullback_soft_override_size_multiplier:</strong> Penalización al tamaño de posición al forzar entrada por override (Ej. 0.7 = 70% del lotaje normal).</li>
            <li><strong>alignment_relax_max_dist_pct:</strong> Distancia clave hacia la EMA200 para ignorar si las otras medias no están perfectamente alineadas.</li>
            <li><strong>dual_vwap_mode:</strong> "LIVE" (Se ejecuta orden real) o "SHADOW" (Modo simulación u observador).</li>
          </ul>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "220px 1fr", gap: 10, alignItems: "start" }}>
          <label>
            <LabelWithHint text="DAY_SYMBOL_OVERRIDES" hint={TOOLTIP_TEXTS.DAY_SYMBOL_OVERRIDES} />
          </label>
          <textarea
            value={daySymbolOverridesText}
            onChange={(e) => setDaySymbolOverridesText(e.target.value)}
            rows={14}
            spellCheck={false}
            style={{
              padding: 10,
              borderRadius: 8,
              border: "1px solid #c7d2e2",
              fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
              fontSize: 12,
              lineHeight: 1.35,
              width: "100%",
            }}
          />
        </div>
      </div>

      <div style={{ display: "flex", gap: 10 }}>
        <button
          onClick={handleSaveOnly}
          disabled={saving || applying}
          style={{ border: "1px solid #9ab0cb", background: "#f6fbff", borderRadius: 8, padding: "10px 14px", cursor: "pointer" }}
        >
          {saving ? "Guardando..." : "Guardar (sin reinicio)"}
        </button>
        <button
          onClick={handleSaveAndApply}
          disabled={saving || applying}
          style={{ border: "1px solid #284b8f", background: "#2f66c8", color: "#fff", borderRadius: 8, padding: "10px 14px", cursor: "pointer" }}
        >
          {applying ? "Aplicando..." : "Guardar y Aplicar (STOP_APP + START_APP)"}
        </button>
      </div>

      {/* BLOCK REASONS DICTIONARY */}
      <div style={{ marginTop: '40px', border: '1px solid #d9e0ea', borderRadius: '10px', overflow: 'hidden' }}>
          <div style={{ padding: '12px 16px', backgroundColor: '#f8fbff', borderBottom: '1px solid #d9e0ea', fontWeight: 'bold', color: '#284b8f' }}>
              📖 Diccionario de Causas de Bloqueo (Block Reasons)
          </div>
          <div style={{ padding: '16px', backgroundColor: '#fff' }}>
              <p style={{ margin: '0 0 16px 0', fontSize: '13px', color: '#54607a' }}>
                  Referencia de los códigos de bloqueo más comunes generados por el pipeline de validación y control de calidad operativa de las señales de Inteligencia Artificial y Filtros Cuantitativos.
              </p>
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
                    <thead>
                        <tr style={{ borderBottom: '2px solid #e2e8f0', color: '#54607a', textAlign: 'left' }}>
                            <th style={{ padding: '8px 10px', width: '35%' }}>Código Interno (Prefijo)</th>
                            <th style={{ padding: '8px 10px', width: '65%' }}>Descripción Técnica / Mecanismo de Prevención</th>
                        </tr>
                    </thead>
                    <tbody>
                        {[
                            {
                                code: "ALIGNMENT_MISMATCH_EMAS",
                                desc: "Incongruencia de mediano plazo. El precio intentó operar en contra de la tendencia principal dictada por el cruce de las MMEs (EMA50 y EMA200)."
                            },
                            {
                                code: "Anti-Climax",
                                desc: "Desproporción en el tamaño de vela. Su rango excede drásticamente la volatilidad promedio del límite (ATR), detectando un evento inminente de trampa, manipulación o 'Pump & Dump' en lugar de un rally saludable."
                            },
                            {
                                code: "Impulse Block / Active Trade Exists",
                                desc: "Control de exposición. Ya existe una operación activa/enviada para dicho activo y el sistema de piramidación (Add-ons) no permite promedios al alza en configuración actual."
                            },
                            {
                                code: "Impulse Exhaustion",
                                desc: "Conteo excesivo de velas directas ininterrumpidas (Velas climáticas). Alerta inminente de reversión a la media (Pullback), denegando entrada temprana."
                            },
                            {
                                code: "Low Trigger RVOL",
                                desc: "Volumen térmico apagado. El Volumen Relativo (RVOL) de la señal no supera el umbral estadístico requerido para validar una ruptura estructural sólida."
                            },
                            {
                                code: "Low Volatility",
                                desc: "Rechazo de Choppy Market. El rango de comercio intradía está tan comprimido que los Take-Profits potenciales serían superados por el spread y fricción operativa de OKX."
                            },
                            {
                                code: "OKX Error",
                                desc: "Denegación directa del Exchange. Errores estrictos API, como balance insuficiente (Insuficient funds), restricciones de decimales/lote o mantenimiento temporal de la red OKX."
                            },
                            {
                                code: "PULLBACK_TOO_FAR",
                                desc: "Retroceso agrietado en el DAY_MODE (Fibonacci profundo u holgura sobre-extendida hacia niveles medios). Señal indicativa de que la micro-tendencia falló y el mercado reestructuró en sentido contrario."
                            },
                            {
                                code: "Range Bias Veto / Volatility Bias",
                                desc: "Protección Climática Direccional. El analizador madre del comportamiento de Bitcoin estipuló un régimen errático o en rango, abortando operaciones dependientes del momento sostenido."
                            },
                            {
                                code: "Rollout Auto-Guard",
                                desc: "Kill-Switch Dinámico. El modo detectó un pobre historial reciente (Ej. 3-4 Stop-Loss consecutivos dentro de ventana temporal de Lookback) activando la exclusión forzosa del activo hasta nueva notificación."
                            },
                            {
                                code: "STRUCTURE_MISMATCH_EMAX",
                                desc: "Choque con soporte primario; a pesar de formarse una señal, el precio cotiza del lado incorrecto de los promedios primarios impidiendo respaldar la direccionalidad del mercado."
                            },
                            {
                                code: "Score Low",
                                desc: "Umbral de Calidad no alcanzado. La suma escalar ponderada por los módulos del cuantificador algorítmico no es suficiente para arriesgar capital. Requiere un ADX mayor o cruce mejor definido."
                            },
                            {
                                code: "Session Block",
                                desc: "Veto algorítmico por Horarios Institucionales Vírgenes o Overlaps (Kill-Zones) en circunstancias de poco empuje direccional. Evita cazar falsos rompimientos en sesion asiática."
                            },
                            {
                                code: "Structuring Error",
                                desc: "Fallo algebraico interno: Imposibilidad de formular niveles concretos y factibles para Take-Profit y Stop-Loss sin infringir el risk-allowance (Margen asignado y relación MFE/MAE)."
                            },
                            {
                                code: "SuperTrend / Countertrend Block",
                                desc: "Choque de tendencia agresiva. A menudo un 'Countertrend_Short_Block_Bull_Context'. Impide tomar operaciones en dirección opuesta (Ej. Shorting) en el momento pico defensivo de un mercado fuertemente alcista (Pared defensiva algoritmica)."
                            },
                            {
                                code: "Timing Block",
                                desc: "Inoperatibilidad con base en Distancia de Precio o VWAP. El momento y precio de cruce (Secondary y Session limits) no ofrecen un 'Discount' sensato frente al riesgo implícito."
                            },
                            {
                                code: "Trend Quality Block (CHOP_)",
                                desc: "Falsos Positivos de Consolidación Múltiple; el mercado sufre ruido crónico, como un Squeeze apretado, Flat EMAs y bandas de Bollinger paralizadas."
                            },
                            {
                                code: "SIGNAL_ONLY / SUB80",
                                desc: "Confianza Estructural Inferior a Ejecución Ciega. Clasificadas como setup experimental del bot, siendo solo depositadas en el watchlist y exentas del ruteo a OKX salvo flag explícita manual."
                            }
                        ].map((item, idx) => (
                            <tr key={idx} style={{ borderBottom: '1px solid #f8fbff', backgroundColor: idx % 2 === 0 ? '#fff' : '#fafcfd' }}>
                                <td style={{ padding: '10px', color: '#1e293b', fontWeight: 'bold', verticalAlign: 'top', borderRight: '1px solid #f1f5f9' }}>{item.code}</td>
                                <td style={{ padding: '10px', color: '#475569', lineHeight: '1.4' }}>{item.desc}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
              </div>
          </div>
      </div>
    </div>
  );
}
