import { useEffect, useRef, useState, useCallback } from "react";
import {
  createChart,
  ColorType,
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
  MouseEventParams,
  IChartApi,
  TickMarkType
} from "lightweight-charts";
import { getPrices, getSignals, getSignalHistory, getAssets, toggleAssetBot, executeTrade, getTicker, getSignalScores, getStructure, getSettings, updateDayMode, updateMorningShield } from "../api";
import jsPDF from "jspdf";
import autoTable from "jspdf-autotable";
import * as XLSX from "xlsx";

// --- INDICATORS CALCULATIONS ---

function calculateSMA(data: any[], period: number) {
  if (data.length < period) return [];
  let sma = [];
  for (let i = period - 1; i < data.length; i++) {
    const sum = data.slice(i - period + 1, i + 1).reduce((acc: number, val: any) => acc + val.close, 0);
    sma.push({ time: data[i].time, value: sum / period });
  }
  return sma;
}

function calculateBollingerBands(data: any[], period = 20, multiplier = 2) {
  if (data.length < period) return { upper: [], lower: [], middle: [] };

  let upper = [];
  let lower = [];
  let middle = [];

  for (let i = period - 1; i < data.length; i++) {
    const slice = data.slice(i - period + 1, i + 1);
    const sum = slice.reduce((acc: number, val: any) => acc + val.close, 0);
    const mean = sum / period;

    const squaredDiffs = slice.map((val: any) => Math.pow(val.close - mean, 2));
    const variance = squaredDiffs.reduce((acc: number, val: number) => acc + val, 0) / period;
    const stdDev = Math.sqrt(variance);

    middle.push({ time: data[i].time, value: mean });
    upper.push({ time: data[i].time, value: mean + multiplier * stdDev });
    lower.push({ time: data[i].time, value: mean - multiplier * stdDev });
  }
  return { upper, lower, middle };
}

function calculateEMA(data: any[], period: number) {
  if (data.length < period) return [];
  const k = 2 / (period + 1);
  let emaArray = [];

  let seedSum = 0;
  for (let i = 0; i < period; i++) {
    seedSum += data[i].close;
  }
  let ema = seedSum / period;
  emaArray.push({ time: data[period - 1].time, value: ema });

  for (let i = period; i < data.length; i++) {
    const price = data[i].close;
    ema = price * k + ema * (1 - k);
    emaArray.push({ time: data[i].time, value: ema });
  }
  return emaArray;
}

function calculateRSI(data: any[], period = 14) {
  if (data.length <= period) return [];

  let rsiArray = [];
  let gains = 0;
  let losses = 0;

  for (let i = 1; i <= period; i++) {
    const change = data[i].close - data[i - 1].close;
    if (change > 0) gains += change;
    else losses += Math.abs(change);
  }

  let avgGain = gains / period;
  let avgLoss = losses / period;

  // First RSI
  let rs = avgLoss === 0 ? 100 : avgGain / avgLoss;
  let rsi = 100 - (100 / (1 + rs));
  rsiArray.push({ time: data[period].time, value: rsi });

  for (let i = period + 1; i < data.length; i++) {
    const change = data[i].close - data[i - 1].close;
    const gain = change > 0 ? change : 0;
    const loss = change < 0 ? Math.abs(change) : 0;

    avgGain = ((avgGain * (period - 1)) + gain) / period;
    avgLoss = ((avgLoss * (period - 1)) + loss) / period;

    rs = avgLoss === 0 ? 100 : avgGain / avgLoss;
    rsi = 100 - (100 / (1 + rs));
    rsiArray.push({ time: data[i].time, value: rsi });
  }

  return rsiArray;
}

function calculateVWAP(data: any[]) {
  // VWAP alineado con backend worker:
  // - Typical Price = (H + L + C) / 3
  // - Acumulado por día UTC (reset diario)
  if (data.length === 0) return [];

  let cumPV = 0;
  let cumVol = 0;
  let vwapArray = [];
  let lastDayKey: string | null = null;

  for (let i = 0; i < data.length; i++) {
    const close = data[i].close;
    const high = data[i].high ?? close;
    const low = data[i].low ?? close;
    const price = (high + low + close) / 3;
    const vol = data[i].volume;

    // Reset diario UTC para mantener coherencia con backend.
    if (typeof data[i].time === "number") {
      const dt = new Date(data[i].time * 1000);
      const dayKey = `${dt.getUTCFullYear()}-${String(dt.getUTCMonth() + 1).padStart(2, "0")}-${String(dt.getUTCDate()).padStart(2, "0")}`;
      if (lastDayKey === null || dayKey !== lastDayKey) {
        cumPV = 0;
        cumVol = 0;
        lastDayKey = dayKey;
      }
    }

    if (vol !== undefined && vol !== null) {
      cumPV += price * vol;
      cumVol += vol;

      const vwap = cumVol !== 0 ? cumPV / cumVol : price;
      vwapArray.push({ time: data[i].time, value: vwap });
    } else {
      // Fallback if no volume, just use close
      vwapArray.push({ time: data[i].time, value: data[i].close });
    }
  }
  return vwapArray;
}

function calculateSuperTrend(data: any[], period = 10, multiplier = 3.0) {
  if (data.length <= period) return [];

  let atrArray = new Array(data.length).fill(0);
  let trArray = [data[0].high - data[0].low];
  for (let i = 1; i < data.length; i++) {
    const h = data[i].high ?? data[i].close;
    const l = data[i].low ?? data[i].close;
    const prevC = data[i - 1].close;
    trArray.push(Math.max(h - l, Math.abs(h - prevC), Math.abs(l - prevC)));
  }

  let atrSum = 0;
  for (let i = 1; i <= period; i++) atrSum += trArray[i];
  let currentAtr = atrSum / period;
  atrArray[period] = currentAtr;
  
  for (let i = period + 1; i < data.length; i++) {
    currentAtr = (currentAtr * (period - 1) + trArray[i]) / period;
    atrArray[i] = currentAtr;
  }

  let superTrend = [];
  let upperband = new Array(data.length).fill(0);
  let lowerband = new Array(data.length).fill(0);
  let direction = new Array(data.length).fill(1);
  let stLine = new Array(data.length).fill(0);

  for (let i = period; i < data.length; i++) {
    const hl2 = ((data[i].high ?? data[i].close) + (data[i].low ?? data[i].close)) / 2;
    const basicUpper = hl2 + multiplier * atrArray[i];
    const basicLower = hl2 - multiplier * atrArray[i];

    if (i === period) {
      upperband[i] = basicUpper;
      lowerband[i] = basicLower;
      direction[i] = -1;
      stLine[i] = basicUpper;
    } else {
      upperband[i] = (basicUpper < upperband[i - 1] || data[i - 1].close > upperband[i - 1]) ? basicUpper : upperband[i - 1];
      lowerband[i] = (basicLower > lowerband[i - 1] || data[i - 1].close < lowerband[i - 1]) ? basicLower : lowerband[i - 1];

      if (stLine[i - 1] === upperband[i - 1] && data[i].close > upperband[i]) {
        direction[i] = 1;
      } else if (stLine[i - 1] === lowerband[i - 1] && data[i].close < lowerband[i]) {
        direction[i] = -1;
      } else {
        direction[i] = direction[i - 1];
      }

      stLine[i] = direction[i] === 1 ? lowerband[i] : upperband[i];
    }
    
    superTrend.push({
      time: data[i].time,
      value: stLine[i],
      color: direction[i] === 1 ? '#00E676' : '#FF5252'
    });
  }
  return superTrend;
}

function calculateMACD(data: any[], fastPeriod = 12, slowPeriod = 26, signalPeriod = 9) {
  const emaFast = calculateEMA(data, fastPeriod);
  const emaSlow = calculateEMA(data, slowPeriod);

  // Map to dictionary for easy lookup by time
  const fastMap = new Map(emaFast.map(i => [i.time, i.value]));
  const slowMap = new Map(emaSlow.map(i => [i.time, i.value]));

  const macdLine: any[] = [];

  // Calculate MACD Line
  for (const item of data) {
    const f = fastMap.get(item.time);
    const s = slowMap.get(item.time);
    if (f !== undefined && s !== undefined) {
      macdLine.push({ time: item.time, value: f - s, close: f - s }); // .close property for next EMA calc
    }
  }

  // Calculate Signal Line (EMA of MACD Line)
  const signalLineRaw = calculateEMA(macdLine, signalPeriod);
  const signalMap = new Map(signalLineRaw.map(i => [i.time, i.value]));

  const histogram: any[] = [];
  const macdFinal: any[] = [];
  const signalFinal: any[] = [];

  for (const item of macdLine) {
    const s = signalMap.get(item.time);
    if (s !== undefined) {
      const histVal = item.value - s;
      histogram.push({
        time: item.time,
        value: histVal,
        color: histVal >= 0 ? '#26a69a' : '#ef5350'
      });
      macdFinal.push({ time: item.time, value: item.value });
      signalFinal.push({ time: item.time, value: s });
    }
  }

  return { macd: macdFinal, signal: signalFinal, histogram };
}

// --- HELPERS ---

const formatPrice = (val: number | string | undefined | null) => {
  if (val === undefined || val === null) return '-';
  const num = Number(val);
  if (isNaN(num)) return typeof val === 'string' ? val : '-';
  if (num === 0) return "0.00";
  const abs = Math.abs(num);
  if (abs < 0.001) return num.toFixed(8);
  if (abs < 1) return num.toFixed(6);
  if (abs < 10) return num.toFixed(4);
  return num.toFixed(2);
};

// Helper for sessions
const getSessionName = (timeSec: number) => {
  const h = new Date(timeSec * 1000).getUTCHours();
  if (h >= 13 && h < 16) return '🚀 NY-Londres OVERLAP';
  else if (h >= 16 && h < 17) return '🔴 Sesión NY';
  else if (h >= 18 && h < 22) return '🔴 Sesión NY';
  else if (h >= 8 && h < 13) return '🟢 Sesión Londres';
  else if (h >= 2 && h < 8) return '🔵 Sesión Asia';
  return '⛔ Kill Zone';
};

// --- COMPONENTS ---



function ScoreModal({ signal, onClose }: { signal: any; onClose: () => void }) {
  const [scores, setScores] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getSignalScores(signal.id)
      .then(res => setScores(res.data))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [signal.id]);

  return (
    <div style={{
      position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
      backgroundColor: 'rgba(0,0,0,0.5)', zIndex: 9999,
      display: 'flex', justifyContent: 'center', alignItems: 'center'
    }}>
      <div style={{
        backgroundColor: 'white', padding: '20px', borderRadius: '8px',
        width: '500px', maxHeight: '80vh', overflowY: 'auto',
        boxShadow: '0 4px 6px rgba(0,0,0,0.1)'
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '15px', alignItems: 'center' }}>
          <h3 style={{ margin: 0 }}>🔍 Auditoría de Señal #{signal.id}</h3>
          <button onClick={onClose} style={{ border: 'none', background: 'transparent', cursor: 'pointer', fontSize: '1.2rem' }}>✖️</button>
        </div>

        <div style={{ marginBottom: '10px', fontSize: '0.9rem', color: '#555' }}>
          <strong>{signal.asset?.symbol}</strong> - {signal.signal} ({new Date(signal.timestamp).toLocaleString()})
        </div>

        {loading ? (
          <div>Cargando detalles...</div>
        ) : scores.length === 0 ? (
          <div style={{ color: '#888', fontStyle: 'italic' }}>No hay desglose disponible para esta señal antigua.</div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.9rem' }}>
            <thead>
              <tr style={{ background: '#f5f5f5', textAlign: 'left', borderBottom: '1px solid #ddd' }}>
                <th style={{ padding: '8px' }}>Componente</th>
                <th style={{ padding: '8px' }}>Desc.</th>
                <th style={{ padding: '8px', textAlign: 'right' }}>Puntos</th>
              </tr>
            </thead>
            <tbody>
              {scores.map((item, idx) => (
                <tr key={idx} style={{ borderBottom: '1px solid #eee' }}>
                  <td style={{ padding: '8px', fontWeight: 'bold' }}>{item.component}</td>
                  <td style={{ padding: '8px', color: '#666' }}>{item.description}</td>
                  <td style={{ padding: '8px', textAlign: 'right', color: '#2962FF', fontWeight: 'bold' }}>+{item.score}</td>
                </tr>
              ))}
              <tr style={{ borderTop: '2px solid #ccc', backgroundColor: '#fafafa' }}>
                <td colSpan={2} style={{ padding: '8px', textAlign: 'right', fontWeight: 'bold' }}>TOTAL SCORE:</td>
                <td style={{ padding: '8px', textAlign: 'right', fontWeight: 'bold', fontSize: '1.1rem' }}>{scores.reduce((a, b) => a + b.score, 0)}</td>
              </tr>
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

function ChartLegend({ data }: { data: any }) {
  if (!data) return null;
  return (
    <div style={{
      position: 'absolute',
      top: 10,
      left: '50%',
      transform: 'translateX(-50%)',
      zIndex: 20,
      fontSize: '12px',
      fontFamily: 'monospace',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      padding: '4px 12px',
      borderRadius: '20px',
      pointerEvents: 'none',
      border: '1px solid #ddd',
      boxShadow: '0 2px 4px rgba(0,0,0,0.1)',
      display: 'flex',
      gap: '15px',
      whiteSpace: 'nowrap',
      flexWrap: 'wrap',
      justifyContent: 'center'
    }}>
      <div style={{ color: data.candleColor || '#333', fontWeight: 'bold' }}>
        O:{formatPrice(data.open)} H:{formatPrice(data.high)} L:{formatPrice(data.low)} C:{formatPrice(data.close)}
      </div>
      {data.ema20 && <span style={{ color: '#FFEB3B', fontWeight: 'bold' }}>EMA20:{formatPrice(data.ema20)}</span>}
      {data.ema50 && <span style={{ color: '#2962FF' }}>EMA50:{formatPrice(data.ema50)}</span>}
      {data.ema200 && <span style={{ color: '#FF6D00' }}>EMA200:{formatPrice(data.ema200)}</span>}
      {data.vwap && <span style={{ color: '#E91E63', fontWeight: 'bold' }}>VWAP:{formatPrice(data.vwap)}</span>}
      {data.bbUpper && <span style={{ color: '#00796B' }}>BB:{formatPrice(data.bbUpper)}|{formatPrice(data.bbLower)}</span>}
      {data.rsi && <span style={{ color: '#9C27B0' }}>RSI:{data.rsi.toFixed(1)}</span>}
      {data.macdHist !== undefined && <span style={{ color: '#333' }}>
        MACD: <span style={{ color: '#2962FF' }}>{data.macd?.toFixed(2)}</span> | <span style={{ color: '#FF6D00' }}>{data.macdSig?.toFixed(2)}</span> | <span style={{ color: data.macdHist >= 0 ? '#26a69a' : '#ef5350' }}>{data.macdHist?.toFixed(2)}</span>
      </span>}
      {data.st !== undefined && <span style={{ color: data.stColor || '#333', fontWeight: 'bold' }}>ST:{formatPrice(data.st)}</span>}
      {data.sessionName && <span style={{ backgroundColor: '#212121', color: '#fff', padding: '2px 8px', borderRadius: '4px', fontWeight: 'bold' }}>
        {data.sessionName}
      </span>}
    </div>
  );
}

const SignalHistoryTable = ({
  signals,
  highlightedId,
  viewMode,
  currentTicker,
  onManualTrade
}: {
  signals: any[],
  highlightedId?: number | null,
  viewMode: 'FUTURES' | 'SPOT',
  currentTicker: Record<string, number>,
  onManualTrade: (type: 'LONG' | 'SHORT', sl?: number, tp?: number, entry?: number, symbol?: string) => void;
}) => {
  // Filter out HOLD signals. Show ENTRY signals always (even low confidence) if they triggered Day Mode
  const meaningfulSignals = signals?.filter(s =>
    s.signal !== 'HOLD' &&
    (s.confidence >= 0.5 || s.signal.includes('ENTRY'))
  ) || [];

  // --- EXPORT LOGIC ---
  const parseSignal = (s: any) => {
    let metrics: any = {};
    if (s.reason_text && (s.reason_text.startsWith('{') || s.reason_text.trim().startsWith('{'))) {
      try { metrics = JSON.parse(s.reason_text); } catch (e) { }
    } else if (typeof s.reason_text === 'string') {
      const text = s.reason_text;
      const extract = (key: string) => {
        const regex = new RegExp(`${key}:\\s*([\\d\\.]+)`);
        const match = text.match(regex);
        return match ? match[1] : null;
      };
      metrics = {
        price: extract('Price'),
        rsi: extract('RSI'),
        bb_low: extract('BB_low') || extract('BB Low'),
        bb_up: extract('BB_up') || extract('BB High'),
        sl: extract('SL'),
        tp1: extract('TP1') || extract('TP'),
        tp2: extract('TP2'),
        tp3: extract('TP3'),
      };
    }

    // View Mode Adapt
    const isBuy = s.signal === 'BUY' || s.signal === 'ENTRY_LONG';
    const isSell = s.signal === 'SELL' || s.signal === 'ENTRY_SHORT';
    const signalLabel = viewMode === 'FUTURES'
      ? (isBuy ? 'LONG' : isSell ? 'SHORT' : s.signal)
      : (isBuy ? 'BUY' : isSell ? 'SELL' : s.signal);

    // Hide Logic
    const hideExit = (viewMode === 'SPOT' && isSell);

    // --- PnL / Watcher Logic ---
    const symbol = s.asset?.symbol;
    const currPrice = currentTicker[symbol];
    const slVal = parseFloat(metrics.sl);
    const tp3Val = parseFloat(metrics.tp3);

    let sltpDisplay: string | number = '-';
    let semaforo: 'RED' | 'GREEN' | null = null;

    if (currPrice && !isNaN(slVal) && !isNaN(tp3Val)) {
      if (isBuy) {
        if (currPrice <= slVal) {
          sltpDisplay = slVal;
          semaforo = 'RED';
        } else if (currPrice >= tp3Val) {
          sltpDisplay = tp3Val;
          semaforo = 'GREEN';
        } else {
          sltpDisplay = currPrice;
        }
      } else { // SHORT
        if (currPrice >= slVal) {
          sltpDisplay = slVal;
          semaforo = 'RED';
        } else if (currPrice <= tp3Val) {
          sltpDisplay = tp3Val;
          semaforo = 'GREEN';
        } else {
          sltpDisplay = currPrice;
        }
      }
    } else if (currPrice) {
      sltpDisplay = currPrice;
    }

    const dObj = new Date(s.timestamp.replace(' ', 'T') + 'Z');
    const dateStr = `${dObj.getUTCDate().toString().padStart(2, '0')}/${(dObj.getUTCMonth() + 1).toString().padStart(2, '0')}/${dObj.getUTCFullYear()} ${dObj.getUTCHours().toString().padStart(2, '0')}:${dObj.getUTCMinutes().toString().padStart(2, '0')}:${dObj.getUTCSeconds().toString().padStart(2, '0')}`;

    return {
      date: dateStr,
      signal: signalLabel,
      rawSignal: isBuy ? 'LONG' : 'SHORT',
      price: metrics.price ?? '-',
      score: metrics.score ?? '-',
      rsi: metrics.rsi ?? '-',
      sl: hideExit ? '-' : (metrics.sl ?? '-'),
      tp1: hideExit ? '-' : (metrics.tp1 ?? metrics.tp ?? '-'),
      tp2: hideExit ? '-' : (metrics.tp2 ?? '-'),
      tp3: hideExit ? '-' : (metrics.tp3 ?? '-'),
      reason: s.reason_text,
      // PnL columns
      sltp: typeof sltpDisplay === 'number' ? formatPrice(sltpDisplay) : sltpDisplay,
      semaforo_sltp: semaforo,
      // Pass raw numbers for action
      metricsRaw: metrics
    };
  };



  const handleExportPDF = () => {
    const doc = new jsPDF();
    const tableData = filteredSignals.map(s => {
      const d = parseSignal(s);
      return [d.date, d.signal, d.score, d.price, d.rsi, d.sl, d.tp1, d.tp2, d.sltp, d.semaforo_sltp];
    });

    doc.text(`Signal History (${viewMode})`, 14, 10);

    autoTable(doc, {
      head: [['Date', 'Signal', 'Score', 'Price', 'RSI', 'SL', 'TP1', 'TP2', 'SLTP', 'Semaforo']],
      body: tableData,
      startY: 20,
      styles: { fontSize: 8 },
      headStyles: { fillColor: [41, 98, 255] }
    });

    doc.save(`signals_${viewMode.toLowerCase()}_${new Date().toISOString().slice(0, 10)}.pdf`);
  };

  const handleExportExcel = () => {
    const tableData = filteredSignals.map(s => {
      const d = parseSignal(s);
      return {
        Symbol: s.asset?.symbol,
        Date: d.date,
        Signal: d.signal,
        Score: d.score,
        Price: d.price,
        RSI: d.rsi,
        EMA50: d.metricsRaw?.ema_fast, // Access metricsRaw instead of metrics
        EMA200: d.metricsRaw?.ema_slow,
        BB_Low: d.metricsRaw?.bb_low,
        BB_High: d.metricsRaw?.bb_up,
        SL: d.sl,
        TP1: d.tp1,
        TP2: d.tp2,
        TP3: d.tp3,
        PnL_Pot_Pct: '-', // Placeholder or calculate logic if needed
        SLTP: d.sltp,
        Semaforo_SLTP: d.semaforo_sltp,
        Reason: d.reason
      };
    });

    const ws = XLSX.utils.json_to_sheet(tableData);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Signals");
    XLSX.writeFile(wb, `signals_${viewMode.toLowerCase()}.xlsx`);
  };



  const [selectedSignalForAudit, setSelectedSignalForAudit] = useState<any>(null);

  const [columnVisibility, setColumnVisibility] = useState<Record<string, boolean>>(() => {
    const defaults = {
      action: true,
      strategy: true,
      krypto: true,
      time: true,
      signal_id: true,
      signal: true,
      score: true,
      entry: true,
      real_entry: true,
      rsi: true,
      ema50: false,
      ema200: false,
      bb_low: false,
      bb_high: false,
      sl: true,
      tp1: false,
      tp2: false,
      tp3: true,
      pnl_pot: true,
      sltp: true,
      semaforo: true,
      confianza: true,
      causal_bloqueo: true
    };
    const saved = localStorage.getItem("signal_table_columns");
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        return { ...defaults, ...parsed };
      } catch { return defaults; }
    }
    return defaults;
  });

  const [showSettings, setShowSettings] = useState(false);
  const [cryptoFilter, setCryptoFilter] = useState<string>(() => {
    return localStorage.getItem("signal_table_crypto_filter") || "ALL";
  });
  const [signalFilter, setSignalFilter] = useState<string>(() => {
    return localStorage.getItem("signal_table_signal_filter") || "ALL";
  });
  const [strategyFilter, setStrategyFilter] = useState<string>(() => {
    return localStorage.getItem("signal_table_strategy_filter") || "ALL";
  });
  const [idFilter, setIdFilter] = useState<string>("");

  const toggleColumn = (key: string) => {
    const newVal = { ...columnVisibility, [key]: !columnVisibility[key] };
    setColumnVisibility(newVal);
    localStorage.setItem("signal_table_columns", JSON.stringify(newVal));
  };

  const availableCryptos = Array.from(
    new Set(
      meaningfulSignals
        .map((s: any) => s.asset?.symbol)
        .filter((sym: string | undefined) => !!sym)
    )
  ).sort();

  const availableSignals = Array.from(
    new Set(
      meaningfulSignals
        .map((s: any) => {
          const isBuy = s.signal === 'BUY' || s.signal === 'ENTRY_LONG';
          const isSell = s.signal === 'SELL' || s.signal === 'ENTRY_SHORT';
          return viewMode === 'FUTURES'
            ? (isBuy ? 'LONG' : isSell ? 'SHORT' : s.signal)
            : (isBuy ? 'BUY' : isSell ? 'SELL' : s.signal);
        })
        .filter((sig: string | undefined) => !!sig)
    )
  ).sort();

  const getStrategyLabel = (s: any) => {
    let metrics: any = {};
    if (s.reason_text && typeof s.reason_text === 'string' && s.reason_text.trim().startsWith('{')) {
      try { metrics = JSON.parse(s.reason_text); } catch (e) { }
    }
    let et = String(metrics.execution_type || 'SWING_MODE');
    if (et === 'STANDARD') et = 'SWING_MODE';
    const etUpper = et.toUpperCase();
    let label = etUpper;
    if (etUpper === 'SIGNAL_ONLY_SUB80') label = 'SUB80_WATCHLIST';
    else if (etUpper === 'SIGNAL_ONLY_ASSET_OFF') label = 'ASSET_OFF';
    else if (etUpper === 'SIGNAL_ONLY_BOT_OFF') label = 'BOT_OFF';
    else if (etUpper === 'SIGNAL_ONLY_UNROUTED') label = 'NO_ROUTE';
    else if (etUpper === 'SIGNAL_ONLY_SKIPPED') label = 'SKIPPED';
    else if (etUpper === 'PENDING') label = 'SIGNAL_ONLY';
    return label;
  };

  const availableStrategies = Array.from(
    new Set(
      meaningfulSignals
        .map((s: any) => getStrategyLabel(s))
        .filter((strat: string | undefined) => !!strat)
    )
  ).sort();

  const filteredSignals = meaningfulSignals.filter((s: any) => {
    const matchCrypto = cryptoFilter === "ALL" || s.asset?.symbol === cryptoFilter;

    // For signal filter, we have to mimic the display logic
    const isBuy = s.signal === 'BUY' || s.signal === 'ENTRY_LONG';
    const isSell = s.signal === 'SELL' || s.signal === 'ENTRY_SHORT';
    const displaySignal = viewMode === 'FUTURES'
      ? (isBuy ? 'LONG' : isSell ? 'SHORT' : s.signal)
      : (isBuy ? 'BUY' : isSell ? 'SELL' : s.signal);

    const matchSignal = signalFilter === "ALL" || displaySignal === signalFilter;
    const matchStrategy = strategyFilter === "ALL" || getStrategyLabel(s) === strategyFilter;
    const matchId = !idFilter || String(s.id).includes(idFilter);
    return matchCrypto && matchSignal && matchStrategy && matchId;
  });

  const handleCryptoFilterChange = (value: string) => {
    setCryptoFilter(value);
    localStorage.setItem("signal_table_crypto_filter", value);
  };

  const handleSignalFilterChange = (value: string) => {
    setSignalFilter(value);
    localStorage.setItem("signal_table_signal_filter", value);
  };

  const handleStrategyFilterChange = (value: string) => {
    setStrategyFilter(value);
    localStorage.setItem("signal_table_strategy_filter", value);
  };

  if (meaningfulSignals.length === 0) return <div style={{ padding: 10, color: '#888' }}>No hay señales de COMPRA/VENTA recientes.</div>;

  return (
    <div style={{ padding: 0, borderTop: '1px solid #ccc', marginTop: 0 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 0 }}>
        <h4>📜 Historial de Señales ({viewMode})</h4>
        <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
          <input
            type="text"
            placeholder="🔎 ID..."
            value={idFilter}
            onChange={(e) => setIdFilter(e.target.value)}
            style={{
              padding: '5px 8px',
              border: '1px solid #ccc',
              borderRadius: '4px',
              fontSize: '0.8rem',
              backgroundColor: '#fff',
              width: '80px'
            }}
            title="Buscar por ID"
          />

          <select
            value={signalFilter}
            onChange={(e) => handleSignalFilterChange(e.target.value)}
            style={{
              padding: '5px 8px',
              border: '1px solid #ccc',
              borderRadius: '4px',
              fontSize: '0.8rem',
              backgroundColor: '#fff',
              cursor: 'pointer'
            }}
            title="Filtrar por Señal"
          >
            <option value="ALL">Señal: Todas</option>
            {availableSignals.map((sig) => (
              <option key={sig as string} value={sig as string}>{sig as string}</option>
            ))}
          </select>

          <select
            value={strategyFilter}
            onChange={(e) => handleStrategyFilterChange(e.target.value)}
            style={{
              padding: '5px 8px',
              border: '1px solid #ccc',
              borderRadius: '4px',
              fontSize: '0.8rem',
              backgroundColor: '#fff',
              cursor: 'pointer'
            }}
            title="Filtrar por Estrategia"
          >
            <option value="ALL">Estrategia: Todas</option>
            {availableStrategies.map((strat) => (
              <option key={strat as string} value={strat as string}>{strat as string}</option>
            ))}
          </select>

          <select
            value={cryptoFilter}
            onChange={(e) => handleCryptoFilterChange(e.target.value)}
            style={{
              padding: '5px 8px',
              border: '1px solid #ccc',
              borderRadius: '4px',
              fontSize: '0.8rem',
              backgroundColor: '#fff',
              cursor: 'pointer'
            }}
            title="Filtrar por Crypto"
          >
            <option value="ALL">Crypto: Todas</option>
            {availableCryptos.map((sym) => (
              <option key={sym as string} value={sym as string}>{sym as string}</option>
            ))}
          </select>

          {/* Settings Icon */}
          <div style={{ position: 'relative' }}>
            <button
              onClick={() => setShowSettings(!showSettings)}
              style={{ background: 'transparent', border: 'none', cursor: 'pointer', fontSize: '1.2rem' }}
              title="Configurar Columnas"
            >
              ⚙️
            </button>
            {showSettings && (
              <div style={{
                position: 'absolute',
                top: '100%',
                right: 0,
                background: 'white',
                border: '1px solid #ccc',
                borderRadius: '4px',
                padding: '10px',
                zIndex: 100,
                width: '200px',
                boxShadow: '0 2px 10px rgba(0,0,0,0.1)',
                display: 'flex',
                flexDirection: 'column',
                gap: '5px'
              }}>
                <strong style={{ fontSize: '0.8rem', marginBottom: '5px' }}>Columnas Visibles:</strong>
                {Object.keys(columnVisibility).map(key => (
                  <label key={key} style={{ fontSize: '0.8rem', display: 'flex', alignItems: 'center', gap: '5px', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={columnVisibility[key]}
                      onChange={() => toggleColumn(key)}
                    />
                    {key.toUpperCase().replace('_', ' ')}
                  </label>
                ))}
                <button
                  onClick={() => setShowSettings(false)}
                  style={{ marginTop: '10px', padding: '4px', fontSize: '0.75rem', cursor: 'pointer' }}
                >
                  Cerrar
                </button>
              </div>
            )}
          </div>

          <button onClick={handleExportPDF} style={{ background: '#FF5252', color: 'white', border: 'none', padding: '5px 10px', borderRadius: '4px', cursor: 'pointer' }}>📄 PDF</button>
          <button onClick={handleExportExcel} style={{ background: '#4CAF50', color: 'white', border: 'none', padding: '5px 10px', borderRadius: '4px', cursor: 'pointer' }}>📊 Excel</button>
        </div>
      </div>
      <div style={{ maxHeight: '300px', overflow: 'auto' }}>
        <table style={{ minWidth: '1000px', width: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
          <thead>
            <tr style={{ textAlign: 'left', borderBottom: '2px solid #eee', color: '#666', backgroundColor: '#f9f9f9', whiteSpace: 'nowrap' }}>
              {columnVisibility.action && <th style={{ padding: '8px' }}>Action</th>}
              {columnVisibility.strategy && <th style={{ padding: '8px' }}>Strategy</th>}
              {columnVisibility.krypto && <th style={{ padding: '8px' }}>KRYPTO</th>}
              {columnVisibility.time && <th style={{ padding: '8px' }}>Time</th>}
              {columnVisibility.signal_id && <th style={{ padding: '8px' }}>ID</th>}
              {columnVisibility.signal && <th style={{ padding: '8px' }}>Señal</th>}
              {columnVisibility.score && <th style={{ padding: '8px' }}>Score</th>}
              {columnVisibility.entry && <th style={{ padding: '8px' }}>Precio en Señal</th>}
              {columnVisibility.real_entry && <th style={{ padding: '8px', color: '#1565c0' }}>Precio Entrada</th>}
              {columnVisibility.rsi && <th style={{ padding: '8px' }}>RSI</th>}
              {columnVisibility.ema50 && <th style={{ padding: '8px' }}>EMA 50</th>}
              {columnVisibility.ema200 && <th style={{ padding: '8px' }}>EMA 200</th>}
              {columnVisibility.bb_low && <th style={{ padding: '8px' }}>BB Low</th>}
              {columnVisibility.bb_high && <th style={{ padding: '8px' }}>BB High</th>}
              {columnVisibility.sl && <th style={{ padding: '8px' }}>SL</th>}
              {columnVisibility.tp1 && <th style={{ padding: '8px' }}>TP1</th>}
              {columnVisibility.tp2 && <th style={{ padding: '8px' }}>TP2</th>}
              {columnVisibility.tp3 && <th style={{ padding: '8px' }}>TP3</th>}
              {columnVisibility.pnl_pot && <th style={{ padding: '8px' }}>PnL Potencial % (10x)</th>}
              {columnVisibility.sltp && <th style={{ padding: '8px' }}>SLTP</th>}
              {columnVisibility.semaforo && <th style={{ padding: '8px' }}>Semaforo SLTP</th>}
              {columnVisibility.confianza && <th style={{ padding: '8px' }}>Confianza %</th>}
              {columnVisibility.causal_bloqueo && <th style={{ padding: '8px' }}>Causal Bloqueo</th>}
            </tr>
          </thead>
          <tbody>
            {filteredSignals.length === 0 && (
              <tr>
                <td style={{ padding: '10px', color: '#888' }} colSpan={21}>
                  No hay señales para el filtro seleccionado.
                </td>
              </tr>
            )}
            {filteredSignals.map((s: any) => {
              const isBuy = s.signal === 'BUY' || s.signal === 'ENTRY_LONG';
              const isSell = s.signal === 'SELL' || s.signal === 'ENTRY_SHORT';
              const color = isBuy ? '#4caf50' : isSell ? '#f44336' : '#9e9e9e';
              const isHighlighted = s.id === highlightedId;
              const tradeType = isBuy ? 'LONG' : 'SHORT';

              let metrics: any = {};

              if (s.reason_text && typeof s.reason_text === 'string' && s.reason_text.trim().startsWith('{')) {
                try {
                  metrics = JSON.parse(s.reason_text);
                } catch (e) {
                }
              } else if (s.reason_text && typeof s.reason_text === 'string' && s.reason_text.includes('|')) {
                // Legacy parser omitted
              }

              const getBlockCause = () => {
                const executionType = String(metrics.execution_type || "").toUpperCase();
                const candidates = [
                  metrics.block_reason,
                  metrics.blocked_reason,
                  metrics.block_cause,
                  metrics.guardrail_reason,
                ];
                const explicit = candidates.find((v) => typeof v === "string" && v.trim().length > 0);
                if (explicit) return explicit as string;

                if (executionType.includes("BLOCKED") || executionType.startsWith("SIGNAL_ONLY_") || executionType === "PENDING") {
                  if (typeof metrics.reason === "string" && metrics.reason.trim().length > 0) return metrics.reason;
                  if (typeof metrics.reason_code === "string" && metrics.reason_code.trim().length > 0) return metrics.reason_code;
                  if (typeof s.reason_text === "string" && s.reason_text.trim().length > 0 && !s.reason_text.trim().startsWith("{")) {
                    return s.reason_text.trim();
                  }
                  return (executionType.startsWith("SIGNAL_ONLY_") || executionType === "PENDING")
                    ? "Señal informativa (sin ejecución)"
                    : "Bloqueada por filtros DAY_MODE";
                }
                return "-";
              };

              return (
                <tr
                  key={s.id}
                  id={`signal-row-${s.id}`}
                  style={{
                    borderBottom: '1px solid #f9f9f9',
                    backgroundColor: isHighlighted ? '#e8f5e9' : 'transparent',
                    transition: 'background-color 0.5s ease',
                    whiteSpace: 'nowrap'
                  }}
                >
                  {columnVisibility.action && <td style={{ padding: '6px 8px' }}>
                    <button
                      onClick={() => {
                        const sl = metrics.sl ? parseFloat(metrics.sl) : undefined;
                        // Use TP2 if available (default target)
                        const tp = metrics.tp ? parseFloat(metrics.tp) : undefined;
                        const entry = metrics.price ? parseFloat(metrics.price) : undefined;
                        onManualTrade(tradeType as any, sl, tp, entry, s.asset?.symbol);
                      }}
                      style={{
                        background: tradeType === 'LONG' ? '#2e7d32' : '#c62828',
                        color: 'white',
                        border: 'none',
                        borderRadius: '4px',
                        padding: '4px 8px',
                        cursor: 'pointer',
                        fontSize: '0.75rem'
                      }}
                    >
                      ⚡ Execute
                    </button>
                  </td>}
                  {
                    columnVisibility.strategy && <td style={{ padding: '6px 8px' }}>
                      {(() => {
                        let et = String(metrics.execution_type || 'SWING_MODE');
                        if (et === 'STANDARD') et = 'SWING_MODE';
                        const etUpper = et.toUpperCase();

                        let label = etUpper;
                        if (etUpper === 'SIGNAL_ONLY_SUB80') label = 'SUB80_WATCHLIST';
                        else if (etUpper === 'SIGNAL_ONLY_ASSET_OFF') label = 'ASSET_OFF';
                        else if (etUpper === 'SIGNAL_ONLY_BOT_OFF') label = 'BOT_OFF';
                        else if (etUpper === 'SIGNAL_ONLY_UNROUTED') label = 'NO_ROUTE';
                        else if (etUpper === 'SIGNAL_ONLY_SKIPPED') label = 'SKIPPED';
                        else if (etUpper === 'PENDING') label = 'SIGNAL_ONLY';

                        const isDay = etUpper === 'DAY_MODE' || etUpper === 'DAY_MODE_BLOCKED';
                        const isSwing = etUpper === 'SWING_MODE' || etUpper === 'SWING_MODE_BLOCKED';
                        const isSignalOnly = etUpper.startsWith('SIGNAL_ONLY_') || etUpper === 'PENDING';
                        const bg = isDay ? '#fff3e0' : (isSwing ? '#e3f2fd' : (isSignalOnly ? '#fff8e1' : '#f5f5f5'));
                        const color = isDay ? '#e65100' : (isSwing ? '#1565c0' : (isSignalOnly ? '#8d6e00' : '#666'));
                        return <span style={{ backgroundColor: bg, color: color, padding: '2px 4px', borderRadius: '4px', fontSize: '0.7rem', fontWeight: 'bold' }}>{label}</span>;
                      })()}
                    </td>

                  }
                  {
                    columnVisibility.krypto && <td style={{ padding: '6px 8px', fontWeight: 'bold' }}>
                      {s.asset?.symbol || '-'}
                    </td>
                  }
                  {
                    columnVisibility.time && <td style={{ padding: '6px 8px' }}>
                      {(() => {
                        const dObj = new Date(s.timestamp.replace(' ', 'T') + 'Z');
                        const dateStr = `${dObj.getUTCDate().toString().padStart(2, '0')}/${(dObj.getUTCMonth() + 1).toString().padStart(2, '0')}/${dObj.getUTCFullYear()} ${dObj.getUTCHours().toString().padStart(2, '0')}:${dObj.getUTCMinutes().toString().padStart(2, '0')}:${dObj.getUTCSeconds().toString().padStart(2, '0')}`;
                        return dateStr;
                      })()}
                    </td>
                  }
                  {
                    columnVisibility.signal_id && <td style={{ padding: '6px 8px', fontWeight: 'bold', color: '#1565c0' }}>
                      #{s.id}
                    </td>
                  }
                  {
                    columnVisibility.signal && <td style={{ padding: '6px 8px', fontWeight: 'bold', color: color }}>
                      {viewMode === 'FUTURES'
                        ? (isBuy ? 'LONG' : isSell ? 'SHORT' : s.signal)
                        : (isBuy ? 'BUY' : isSell ? 'SELL' : s.signal)
                      }
                    </td>
                  }
                  {
                    columnVisibility.score && <td style={{ padding: '6px 8px', fontWeight: 'bold' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                        {metrics.score_total ?? metrics.score ?? '-'}
                        <button
                          onClick={() => setSelectedSignalForAudit(s)}
                          style={{ border: 'none', background: 'transparent', cursor: 'pointer', fontSize: '0.8rem' }}
                          title="Ver Desglose"
                        >
                          🔍
                        </button>
                      </div>
                    </td>
                  }
                  {columnVisibility.entry && <td style={{ padding: '6px 8px' }}>{formatPrice(metrics.price)}</td>}
                  {
                    columnVisibility.real_entry && <td style={{ padding: '6px 8px', fontWeight: 'bold', color: '#1565c0' }}>
                      {formatPrice(metrics.limit_price ?? metrics.entry_price ?? metrics.ema_fast ?? metrics.price)}
                    </td>
                  }
                  {columnVisibility.rsi && <td style={{ padding: '6px 8px', color: metrics.rsi < 30 ? '#4caf50' : metrics.rsi > 70 ? '#f44336' : 'inherit' }}>{metrics.rsi ?? '-'}</td>}
                  {columnVisibility.ema50 && <td style={{ padding: '6px 8px', color: '#2962FF' }}>{formatPrice(metrics.ema_fast)}</td>}
                  {columnVisibility.ema200 && <td style={{ padding: '6px 8px', color: '#FF6D00' }}>{formatPrice(metrics.ema_slow)}</td>}
                  {columnVisibility.bb_low && <td style={{ padding: '6px 8px' }}>{formatPrice(metrics.bb_low ?? metrics.bb_lower)}</td>}
                  {columnVisibility.bb_high && <td style={{ padding: '6px 8px' }}>{formatPrice(metrics.bb_up ?? metrics.bb_upper)}</td>}
                  {
                    columnVisibility.sl && <td style={{ padding: '6px 8px', color: '#f44336' }}>
                      {(viewMode === 'SPOT' && isSell) ? '-' : formatPrice(metrics.sl)}
                    </td>
                  }
                  {
                    columnVisibility.tp1 && <td style={{ padding: '6px 8px', color: '#4caf50' }}>
                      {(viewMode === 'SPOT' && isSell) ? '-' : formatPrice(metrics.tp1)}
                    </td>
                  }
                  {
                    columnVisibility.tp2 && <td style={{ padding: '6px 8px', color: '#388E3C' }}>
                      {(viewMode === 'SPOT' && isSell) ? '-' : formatPrice(metrics.tp2)}
                    </td>
                  }
                  {
                    columnVisibility.tp3 && <td style={{ padding: '6px 8px', color: '#6A1B9A' }}>
                      {(viewMode === 'SPOT' && isSell) ? '-' : formatPrice(metrics.tp3)}
                    </td>
                  }
                  {
                    columnVisibility.pnl_pot && <td style={{ padding: '6px 8px', fontWeight: 'bold' }}>
                      {(() => {
                        // Calculation for PnL Potential to TP3 and SL in %
                        const entry = parseFloat(metrics.price);
                        const tp3 = parseFloat(metrics.tp3);
                        const sl = parseFloat(metrics.sl);

                        if (!isNaN(entry) && !isNaN(tp3) && !isNaN(sl)) {
                          let pnlTpPct = 0;
                          let pnlSlPct = 0;

                          if (isBuy) {
                            pnlTpPct = ((tp3 - entry) / entry) * 100 * 10; // 10x leverage
                            pnlSlPct = ((sl - entry) / entry) * 100 * 10;
                          } else { // SHORT
                            pnlTpPct = ((entry - tp3) / entry) * 100 * 10;
                            pnlSlPct = ((entry - sl) / entry) * 100 * 10;
                          }

                          return (
                            <div style={{ fontSize: '0.75rem' }}>
                              <span style={{ color: '#388E3C' }}>Win: {pnlTpPct.toFixed(1)}%</span><br />
                              <span style={{ color: '#d32f2f' }}>Loss: {pnlSlPct.toFixed(1)}%</span>
                            </div>
                          );
                        }
                        return '-';
                      })()}
                    </td>
                  }
                  {
                    columnVisibility.sltp && <td style={{ padding: '6px 8px', fontWeight: 'bold' }}>
                      {(() => {
                        const d = parseSignal(s);
                        return d.sltp;
                      })()}
                    </td>
                  }
                  {
                    columnVisibility.semaforo && <td style={{ padding: '6px 8px', textAlign: 'center' }}>
                      {(() => {
                        const d = parseSignal(s);
                        if (d.semaforo_sltp === 'RED') return <span style={{ display: 'inline-block', width: '12px', height: '12px', borderRadius: '50%', backgroundColor: '#f44336' }}></span>;
                        if (d.semaforo_sltp === 'GREEN') return <span style={{ display: 'inline-block', width: '12px', height: '12px', borderRadius: '50%', backgroundColor: '#4caf50' }}></span>;
                        return null;
                      })()}
                    </td>
                  }
                  {columnVisibility.confianza && <td style={{ padding: '6px 8px', fontWeight: 'bold' }}>{(s.confidence * 100).toFixed(0)}%</td>}
                  {columnVisibility.causal_bloqueo && (
                    <td style={{ padding: '6px 8px', maxWidth: '260px', whiteSpace: 'normal', lineHeight: 1.25 }}>
                      {getBlockCause()}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {
        selectedSignalForAudit && (
          <ScoreModal signal={selectedSignalForAudit} onClose={() => setSelectedSignalForAudit(null)} />
        )
      }
    </div >
  );
}

// --- MAIN COMPONENT ---

export default function PriceChart({
  symbol,
  interval,
  onIntervalChange
}: {
  symbol: string;
  interval: string;
  onIntervalChange: (val: string) => void;
}) {
  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartInstanceRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<any>(null);
  const signalMapRef = useRef<Map<number, number>>(new Map());

  const [legendData, setLegendData] = useState<any>(null);
  const [signalHistory, setSignalHistory] = useState<any[]>([]);
  const [highlightedSignalId, setHighlightedSignalId] = useState<number | null>(null);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [tickerData, setTickerData] = useState<Record<string, number>>({});
  const [viewMode, setViewMode] = useState<'FUTURES' | 'SPOT'>('FUTURES');

  const [visibleIndicators, setVisibleIndicators] = useState(() => {
    const saved = localStorage.getItem("chart_indicators");
    let parsed = saved ? JSON.parse(saved) : { ema: true, bb: true, rsi: true, macd: true, st: false };
    if (parsed.st === undefined) parsed.st = false;
    return parsed;
  });

  const visibleIndicatorsRef = useRef(visibleIndicators);
  useEffect(() => {
    visibleIndicatorsRef.current = visibleIndicators;
  }, [visibleIndicators]);

  const [isBotActive, setIsBotActive] = useState<boolean>(true);
  const [loadingAction, setLoadingAction] = useState<boolean>(false);

  useEffect(() => {
    getAssets().then(res => {
      const asset = res.data.find((a: any) => a.symbol === symbol);
      if (asset) {
        // Now reflects trading status ("Auto Execution")
        setIsBotActive(asset.is_trading_active);
      }
    }).catch(console.error);
  }, [symbol]);

  const [isDayMode, setIsDayMode] = useState<boolean>(false);
  const [isMorningShield, setIsMorningShield] = useState<boolean>(false);

  useEffect(() => {
    getSettings().then(res => {
      setIsDayMode(res.data.day_mode);
      setIsMorningShield(res.data.morning_shield_enabled);
    }).catch(console.error);
  }, []);

  const handleToggleDayMode = async () => {
    if (loadingAction) return;
    setLoadingAction(true);
    try {
      const newState = !isDayMode;
      await updateDayMode(newState);
      setIsDayMode(newState);
    } catch (e) {
      alert("Error updating Day Mode");
      console.error(e);
    } finally {
      setLoadingAction(false);
    }
  };

  const handleToggleMorningShield = async () => {
    if (loadingAction) return;
    setLoadingAction(true);
    try {
      const newState = !isMorningShield;
      await updateMorningShield(newState);
      setIsMorningShield(newState);
    } catch (e) {
      alert("Error updating Morning Shield");
      console.error(e);
    } finally {
      setLoadingAction(false);
    }
  };

  const handleToggleBot = async () => {
    if (loadingAction) return;
    setLoadingAction(true);
    try {
      await toggleAssetBot(symbol, !isBotActive);
      setIsBotActive(!isBotActive);
    } catch (e) {
      alert("Error toggling bot");
      console.error(e);
    } finally {
      setLoadingAction(false);
    }
  };

  const handleManualTrade = async (signal: 'LONG' | 'SHORT', sl?: number, tp?: number, entry?: number, targetSymbol?: string) => {
    const tradeSymbol = targetSymbol || symbol;

    // --- STEP 1: RESOLVE ENTRY PRICE ---
    let finalEntry = entry;
    if (finalEntry === undefined || finalEntry === null) {
      // Usar precio actual como mera referencia para SL/TP y balance, pero la orden irá a MARKET.
      const currentPrice = legendData?.close || tickerData[tradeSymbol];
      if (!currentPrice) {
        alert("Precio actual no disponible. No se puede calcular riesgo mínimo.");
        return;
      }
      finalEntry = Number(currentPrice);
    }
    
    const validEntry = finalEntry as number;

    // --- STEP 2: CALCULATE DEFAULTS FOR SL ---
    // Defecto: 1% distance
    const defaultSL = signal === 'LONG' ? validEntry * 0.99 : validEntry * 1.01;

    // --- STEP 3: RESOLVE SL ---
    let finalSL = sl;
    if (finalSL === undefined) {
      const input = prompt(`Stop Loss para ${signal} (Suggested ~1%)?`, defaultSL.toFixed(4));
      if (input === null) return;
      finalSL = parseFloat(input);
      if (isNaN(finalSL)) { alert("SL inválido"); return; }
    }

    // --- STEP 4: RESOLVE TP ---
    let finalTP = tp;
    if (finalTP === undefined) {
      // Calcular TP dinámico basado en 1.5R (Riesgo real según el SL escogido)
      const riskDistance = Math.abs(validEntry - finalSL);
      const dynamicTP = signal === 'LONG' ? validEntry + (riskDistance * 1.5) : validEntry - (riskDistance * 1.5);
      
      const input = prompt(`Take Profit para ${signal} (Sugerido 1.5R)?`, dynamicTP.toFixed(4));
      if (input === null) return;
      finalTP = parseFloat(input);
      if (isNaN(finalTP)) { alert("TP inválido"); return; }
    }

    // --- CONFIRMATION ---
    const msg = `¿CONFIRMAR TRADE A MERCADO?\n\n` +
      `Symbol: ${tradeSymbol}\n` +
      `Side: ${signal}\n` +
      `Current Ref px: ${finalEntry}\n` +
      `SL: ${finalSL}\n` +
      `TP: ${finalTP}\n\n` +
      `Risk: 10% Balance (Iso 10x)`;

    if (!confirm(msg)) return;

    setLoadingAction(true);
    try {
      const res = await executeTrade({
        symbol: tradeSymbol,
        signal,
        leverage: 10,
        percentage: 10.0,
        sl_price: finalSL,
        tp_price: finalTP,
        entry_price: validEntry,
        order_type: "market"
      });
      alert(`✅ Orden enviada: ${res.data.msg}`);
    } catch (e: any) {
      alert(`❌ Error: ${e.response?.data?.detail || e.message}`);
    } finally {
      setLoadingAction(false);
    }
  };

  const toggleIndicator = (key: string) => {
    const newState = { ...visibleIndicators, [key]: !visibleIndicators[key as keyof typeof visibleIndicators] };
    setVisibleIndicators(newState);
    localStorage.setItem("chart_indicators", JSON.stringify(newState));
  };

  // --- DYNAMIC LAYOUT ENGINE (From V2) ---
  useEffect(() => {
    if (!seriesRef.current || !chartInstanceRef.current) return;
    const { ema20, ema50, ema200, bbUpper, bbLower, rsi, macdLine, signalLine, macdHist } = seriesRef.current;
    const chart = chartInstanceRef.current;

    // 1. Toggle Series Visibility
    if (ema20) ema20.applyOptions({ visible: visibleIndicators.ema });
    if (ema50) ema50.applyOptions({ visible: visibleIndicators.ema });
    if (ema200) ema200.applyOptions({ visible: visibleIndicators.ema });
    if (bbUpper) bbUpper.applyOptions({ visible: visibleIndicators.bb });
    if (bbLower) bbLower.applyOptions({ visible: visibleIndicators.bb });
    if (seriesRef.current?.stSeries) seriesRef.current.stSeries.applyOptions({ visible: visibleIndicators.st });

    if (rsi) rsi.applyOptions({ visible: visibleIndicators.rsi });

    if (macdLine) macdLine.applyOptions({ visible: visibleIndicators.macd });
    if (signalLine) signalLine.applyOptions({ visible: visibleIndicators.macd });

    // 2. Layout Calculation (Overlay Mode: One pane slot shared)
    const totalPaneHeight = (visibleIndicators.macd || visibleIndicators.rsi) ? 0.25 : 0;

    const bottomMargin = totalPaneHeight + 0.05;

    // Main Chart (Right Scale)
    if (chart) {
      chart.priceScale('right').applyOptions({ scaleMargins: { top: 0.1, bottom: bottomMargin } });
    }
    const availableHeight = 1.0 - 0.1 - bottomMargin;
    const volTop = 0.1 + (availableHeight * 0.82);
    chart.priceScale('left').applyOptions({ scaleMargins: { top: volTop, bottom: bottomMargin } });

    let currentBottomMargin = 0;

    // Stack from bottom: Shared pane for RSI & MACD
    const PANE_SIZE = 0.25;

    // Check if we need to reserve space
    if (visibleIndicators.macd || visibleIndicators.rsi) {
      const paneMargins = {
        top: 1.0 - currentBottomMargin - PANE_SIZE + 0.05,
        bottom: currentBottomMargin
      };

      if (visibleIndicators.macd) {
        chart.priceScale('macd').applyOptions({ visible: true, scaleMargins: paneMargins });
      } else {
        chart.priceScale('macd').applyOptions({ visible: false });
      }

      if (visibleIndicators.rsi) {
        chart.priceScale('rsi').applyOptions({ visible: true, scaleMargins: paneMargins });
      } else {
        chart.priceScale('rsi').applyOptions({ visible: false });
      }

      currentBottomMargin += PANE_SIZE;
    } else {
      chart.priceScale('macd').applyOptions({ visible: false });
      chart.priceScale('rsi').applyOptions({ visible: false });
    }

  }, [visibleIndicators]);

  const updateData = useCallback(async () => {
    try {
      const res = await getPrices(symbol, 5000, interval);
      await getSignals(symbol).catch(() => null);

      // Fetch concurrent ticker data for the table
      getTicker().then(r => setTickerData(r.data)).catch(console.error);

      let currentSignals: any[] = [];
      const histRes = await getSignalHistory(undefined, 2000).catch(() => null);
      if (histRes && histRes.data) {
        currentSignals = histRes.data;
        setSignalHistory(histRes.data);
      }

      if (!res.data || !Array.isArray(res.data) || res.data.length === 0) {
        if (res.data && res.data.length === 0) setErrorMsg("No hay datos aún.");
        return;
      }
      setErrorMsg("");

      const raw = res.data.map((d: any) => {
        if (!d.timestamp) return null;
        const timeStr = d.timestamp.replace(' ', 'T') + 'Z';
        const t = new Date(timeStr).getTime() / 1000;
        if (isNaN(t)) return null;
        return { ...d, time: t };
      }).filter((d: any) => d !== null);

      if (raw.length === 0) {
        setErrorMsg("Datos de precios inválidos o vacíos.");
        return;
      }

      raw.sort((a: any, b: any) => a.time - b.time);

      const uniqueData: any[] = [];
      const seen = new Set();
      for (const item of raw) {
        if (!seen.has(item.time)) {
          seen.add(item.time);
          uniqueData.push(item);
        }
      }

      if (uniqueData.length === 0) return;

      const candles = uniqueData.map((d: any) => ({
        time: d.time, open: d.open, high: d.high, low: d.low, close: d.close
      }));

      const volumes = uniqueData.map((d: any) => ({
        time: d.time, value: d.volume,
        color: d.close >= d.open ? 'rgba(38, 166, 154, 0.5)' : 'rgba(239, 83, 80, 0.5)',
      }));

      // --- SESSION RIBBON MAPPER ---
      const sessionsMap = uniqueData.map((d: any) => {
        const h = new Date(d.time * 1000).getUTCHours();
        let color = '#757575'; // Dead/Kill zones (Gris oscuro)
        if (h >= 13 && h < 16) color = '#FF9800'; // Overlap (Naranja violento)
        else if (h >= 16 && h < 17) color = '#F44336'; // NY remaining
        else if (h >= 18 && h < 22) color = '#F44336'; // NY remaining
        else if (h >= 8 && h < 13) color = '#4CAF50'; // London (Verde)
        else if (h >= 2 && h < 8) color = '#2196F3';  // Asia (Azul)
        return { time: d.time, value: 1, color };
      });

      // V2 uses EMA 50 and 200 (Restored) + EMA 20 (Sniper)
      const ema20 = calculateEMA(uniqueData, 20);
      const ema50 = calculateEMA(uniqueData, 50);
      const ema200 = calculateEMA(uniqueData, 200);
      const vwap = calculateVWAP(uniqueData);
      const rsi14 = calculateRSI(uniqueData, 14);
      const bb = calculateBollingerBands(uniqueData, 20, 2);
      const macd = calculateMACD(uniqueData, 12, 26, 9);
      const stData = calculateSuperTrend(uniqueData, 10, 3.0);

      if (seriesRef.current) {
        seriesRef.current.candles.setData(candles);
        seriesRef.current.volume.setData(volumes);
        if (seriesRef.current.ema20) seriesRef.current.ema20.setData(ema20);
        if (seriesRef.current.ema50) seriesRef.current.ema50.setData(ema50);
        if (seriesRef.current.ema200) seriesRef.current.ema200.setData(ema200);
        if (seriesRef.current.vwap) seriesRef.current.vwap.setData(vwap);
        seriesRef.current.rsi.setData(rsi14);
        seriesRef.current.bbUpper.setData(bb.upper);
        seriesRef.current.bbLower.setData(bb.lower);
        if (seriesRef.current.stSeries) seriesRef.current.stSeries.setData(stData);

        seriesRef.current.macdLine.setData(macd.macd);
        seriesRef.current.signalLine.setData(macd.signal);
        seriesRef.current.macdHist.setData(macd.histogram);
        if (seriesRef.current.sessions) seriesRef.current.sessions.setData(sessionsMap);

        const last = uniqueData[uniqueData.length - 1];
        const vis = visibleIndicatorsRef.current;
        setLegendData({
          open: last.open, high: last.high, low: last.low, close: last.close,
          volume: last.volume,
          ema20: vis.ema ? ema20[ema20.length - 1]?.value : undefined,
          ema50: vis.ema ? ema50[ema50.length - 1]?.value : undefined,
          ema200: vis.ema ? ema200[ema200.length - 1]?.value : undefined,
          vwap: vis.vwap !== false ? vwap[vwap.length - 1]?.value : undefined,
          rsi: vis.rsi ? rsi14[rsi14.length - 1]?.value : undefined,
          bbUpper: vis.bb ? bb.upper[bb.upper.length - 1]?.value : undefined,
          bbLower: vis.bb ? bb.lower[bb.lower.length - 1]?.value : undefined,
          st: vis.st ? stData[stData.length - 1]?.value : undefined,
          stColor: vis.st ? stData[stData.length - 1]?.color : undefined,
          macd: vis.macd ? macd.macd[macd.macd.length - 1]?.value : undefined,
          macdSig: vis.macd ? macd.signal[macd.signal.length - 1]?.value : undefined,
          macdHist: vis.macd ? macd.histogram[macd.histogram.length - 1]?.value : undefined,
          candleColor: last.close >= last.open ? '#26a69a' : '#ef5350',
          sessionName: getSessionName(last.time)
        });

        const markers: any[] = [];
        signalMapRef.current.clear();
        const signalsForChart = currentSignals.filter((s: any) => s.asset?.symbol === symbol);
        const activeSignals = signalsForChart.filter((s: any) => s.signal !== 'HOLD');

        const getDuration = (intStr: string) => {
          const map: Record<string, number> = { '1m': 60, '5m': 300, '15m': 900, '1h': 3600, '4h': 14400, '1d': 86400 };
          return map[intStr] || 60;
        };
        const duration = getDuration(interval);

        activeSignals.forEach((s: any) => {
          if (!s.timestamp) return;
          let signalTs: number;
          try {
            const sigTimeStr = s.timestamp.replace(' ', 'T') + 'Z';
            signalTs = new Date(sigTimeStr).getTime() / 1000;
            if (isNaN(signalTs)) return;
          } catch (e) { return; }

          let bestMatchTime = null;
          let minDiff = Infinity;
          for (const c of uniqueData) {
            const diff = Math.abs(c.time - signalTs);
            if (diff < minDiff) {
              minDiff = diff;
              bestMatchTime = c.time;
            }
          }

          if (bestMatchTime !== null && minDiff <= (duration * 2)) {
            const isBuy = s.signal === 'BUY' || s.signal === 'ENTRY_LONG';
            const isExitGuard = s.signal === 'EXIT_LONG_GUARD' || s.signal === 'EXIT_SHORT_GUARD';

            if (isExitGuard) {
              const isLongExit = s.signal === 'EXIT_LONG_GUARD';
              markers.push({
                time: bestMatchTime,
                position: isLongExit ? 'aboveBar' : 'belowBar',
                color: '#FF9800', // Orange Warning
                shape: isLongExit ? 'arrowDown' : 'arrowUp',
                text: '🛡️ GUARD',
                size: 2
              });
            } else {
              // Standard Entry Signals
              markers.push({
                time: bestMatchTime,
                position: isBuy ? 'belowBar' : 'aboveBar',
                color: isBuy ? '#00E676' : '#FF1744',
                shape: isBuy ? 'arrowUp' : 'arrowDown',
                text: isBuy ? 'LONG' : 'SHORT',
                size: 2
              });
            }
            signalMapRef.current.set(bestMatchTime as number, s.id);
          }
        });

        // --- FETCH & DRAW MARKET STRUCTURE (New Endpoint) ---
        try {
          const stRes = await getStructure(symbol);
          if (stRes && stRes.data) {
            const r = stRes.data;
            const pivots = r.pivots || [];
            const tl = r.active_trend_line;

            // 1. Pivot Markers
            if (pivots.length > 0) {
              console.log("[Structure] Processing pivots:", pivots.length, "First:", pivots[0]);
              let matchCount = 0;
              pivots.forEach((p: any) => {
                if (!p.time) return;
                let pTime = 0;
                // Handle both ISO string and potential timestamp
                if (typeof p.time === 'string') {
                  pTime = new Date(p.time.replace(' ', 'T') + (p.time.endsWith('Z') ? '' : 'Z')).getTime() / 1000;
                } else {
                  pTime = new Date(p.time).getTime() / 1000;
                }

                const findClosestIndex = (targetTime: number) => {
                  let closestIdx = -1;
                  let minDt = Infinity;
                  for (let i = 0; i < uniqueData.length; i++) {
                    const diff = Math.abs(uniqueData[i].time - targetTime);
                    if (diff < minDt) {
                      minDt = diff;
                      closestIdx = i;
                    }
                  }
                  if (minDt <= (duration * 2.0)) return closestIdx;
                  return -1;
                };

                const idx = findClosestIndex(pTime);
                if (idx !== -1) {
                  matchCount++;
                  const match = uniqueData[idx];
                  const isHigh = p.type === 'HIGH';

                  // Check if a marker already exists at this time (from Signals)
                  const existingMarkerIndex = markers.findIndex(m => Math.abs(m.time - match.time) < 0.001);

                  const pivotText = p.class || (isHigh ? 'H' : 'L');
                  const pivotColor = isHigh ? '#FFea00' : '#00E676'; // Yellow/Gold for Highs, Green for Lows to distinguish

                  if (existingMarkerIndex !== -1) {
                    const existing = markers[existingMarkerIndex];
                    existing.text = `${existing.text} | ${pivotText}`;
                    existing.size = 2;
                  } else {
                    markers.push({
                      time: match.time,
                      position: isHigh ? 'aboveBar' : 'belowBar',
                      color: isHigh ? '#FF1744' : '#00E676',
                      shape: isHigh ? 'arrowDown' : 'arrowUp',
                      text: pivotText,
                      size: 2
                    });
                  }
                }
              });

              console.log("[Structure] Matches found:", matchCount, "Total Markers:", markers.length);

              // Ex-Location of setMarkers
            } else {
              console.warn("[Structure] No pivots returned from API");
            }

            // Trend sessions desactivadas: no dibujar líneas de soporte/resistencia.
          }
        } catch (e) { console.error("Error fetching structure", e); }

        // Final sort, deduplicate and set markers
        markers.sort((a: any, b: any) => a.time - b.time);
        
        // Deduplicate markers with exactly the same time, merging text
        const dedupedMarkers: any[] = [];
        for (const m of markers) {
          if (dedupedMarkers.length > 0 && Math.abs(dedupedMarkers[dedupedMarkers.length - 1].time - m.time) < 0.001) {
            const last = dedupedMarkers[dedupedMarkers.length - 1];
            if (!last.text.includes(m.text)) {
               last.text = `${last.text} | ${m.text}`;
            }
          } else {
            dedupedMarkers.push({...m});
          }
        }

        try {
          if (seriesRef.current?.candles && typeof seriesRef.current.candles.setMarkers === 'function') {
            seriesRef.current.candles.setMarkers(dedupedMarkers);
          }
        } catch(err) {
          console.error("Failed to set chart markers:", err);
        }
      }
    } catch (err: any) {
      console.error(err);
      setErrorMsg(err.message || String(err));
    }
  }, [symbol, interval]);

  useEffect(() => {
    if (!chartContainerRef.current) return;
    if (chartInstanceRef.current) { chartInstanceRef.current.remove(); chartInstanceRef.current = null; }


    if (!chartContainerRef.current) return;

    // Cleanup previous instance if any
    const cleanupChart = () => {
      if (chartInstanceRef.current) {
        chartInstanceRef.current.remove();
        chartInstanceRef.current = null;
      }
    };
    cleanupChart();

    let chart: IChartApi | null = null;
    let resizeObserver: ResizeObserver | null = null;

    const initChart = (width: number, height: number) => {
      if (typeof window === 'undefined' || !chartContainerRef.current) return;
      if (chart) return; // Already initialized
      if (width <= 0 || height <= 0) return;

      chart = createChart(chartContainerRef.current!, {
        layout: { background: { type: ColorType.Solid, color: 'white' }, textColor: '#333' },
        width: width,
        height: height,
        timeScale: {
          timeVisible: true, secondsVisible: false, borderColor: '#e1e3eb',
          tickMarkFormatter: (time: number, tickMarkType: TickMarkType, locale: string) => {
            const date = new Date(time * 1000);
            if (tickMarkType === TickMarkType.Time) {
              const h = date.getUTCHours().toString().padStart(2, '0');
              const m = date.getUTCMinutes().toString().padStart(2, '0');
              return `${h}:${m}`;
            }
            const d = date.getUTCDate().toString().padStart(2, '0');
            const mo = date.toLocaleString('en-GB', { month: 'short', timeZone: 'UTC' });
            return `${d} ${mo}`;
          }
        },
        rightPriceScale: { borderColor: '#e1e3eb', visible: true },
        leftPriceScale: { borderColor: '#e1e3eb', visible: true },
        grid: { vertLines: { visible: false }, horzLines: { visible: false } },
        crosshair: { mode: 1 },
        localization: {
          locale: navigator.language,
          timeFormatter: (time: number) => {
            const date = new Date(time * 1000);
            const h = date.getUTCHours().toString().padStart(2, '0');
            const m = date.getUTCMinutes().toString().padStart(2, '0');
            const d = date.getUTCDate().toString().padStart(2, '0');
            const mo = (date.getUTCMonth() + 1).toString().padStart(2, '0');
            return `${d}/${mo} ${h}:${m}`;
          }
        }
      });
      if (!chart) return;
      chartInstanceRef.current = chart;

      // Series Creation
      const candleSeries = chart.addSeries(CandlestickSeries, { upColor: '#26a69a', downColor: '#ef5350', borderVisible: false, wickUpColor: '#26a69a', wickDownColor: '#ef5350' });

      const initVis = visibleIndicatorsRef.current;
      const addLine = (color: string, title: string, visible: boolean, lineWidth = 1) => {
        return chart.addSeries(LineSeries, { color, lineWidth: lineWidth as any, title, crosshairMarkerVisible: false, lastValueVisible: false, priceLineVisible: false, visible });
      }

      const ema20Series = addLine('#FFEB3B', 'EMA 20', initVis.ema, 2);
      const ema50Series = addLine('#2962FF', 'EMA 50', initVis.ema, 2);
      const ema200Series = addLine('#FF6D00', 'EMA 200', initVis.ema, 2);
      // ADDED VWAP SERIES
      const vwapSeries = addLine('#E91E63', 'VWAP', initVis.vwap !== false, 2);

      const stSeries = chart.addSeries(LineSeries, { title: 'SuperTrend', lineWidth: 2, crosshairMarkerVisible: false, lastValueVisible: true, priceLineVisible: false, visible: initVis.st });

      const bbUpperSeries = addLine('rgba(0, 150, 136, 0.5)', 'BB Up', initVis.bb);
      const bbLowerSeries = addLine('rgba(0, 150, 136, 0.5)', 'BB Low', initVis.bb);
      const volumeSeries = chart.addSeries(HistogramSeries, { color: '#26a69a', priceFormat: { type: 'volume' }, priceScaleId: 'left', lastValueVisible: false, priceLineVisible: false });

      const rsiSeries = chart.addSeries(LineSeries, { color: '#9C27B0', lineWidth: 2, title: 'RSI 14', priceScaleId: 'rsi', crosshairMarkerVisible: true, lastValueVisible: true, priceLineVisible: false, visible: initVis.rsi });
      rsiSeries.createPriceLine({ price: 70, color: '#FF5252', lineWidth: 2, lineStyle: 2, axisLabelVisible: false, title: '' });
      rsiSeries.createPriceLine({ price: 30, color: '#4CAF50', lineWidth: 2, lineStyle: 2, axisLabelVisible: false, title: '' });
      chart.priceScale('rsi').applyOptions({ scaleMargins: { top: 0.7, bottom: 0 } });

      const macdLine = chart.addSeries(LineSeries, { color: '#2962FF', lineWidth: 1, title: 'MACD', priceScaleId: 'macd', visible: initVis.macd, priceLineVisible: false });
      const signalLine = chart.addSeries(LineSeries, { color: '#FF6D00', lineWidth: 1, title: 'Signal', priceScaleId: 'macd', visible: initVis.macd, priceLineVisible: false });
      const macdHist = chart.addSeries(HistogramSeries, { color: '#26a69a', title: 'Hist', priceScaleId: 'macd', visible: initVis.macd, priceLineVisible: false });
      chart.priceScale('macd').applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });

      const sessionsSeries = chart.addSeries(HistogramSeries, { 
        color: '#26a69a', title: '', priceScaleId: 'sessions', 
        visible: true, lastValueVisible: false, priceLineVisible: false 
      });
      chart.priceScale('sessions').applyOptions({ scaleMargins: { top: 0, bottom: 0.96 }, visible: false });

      seriesRef.current = { candles: candleSeries, volume: volumeSeries, ema20: ema20Series, ema50: ema50Series, ema200: ema200Series, vwap: vwapSeries, stSeries, bbUpper: bbUpperSeries, bbLower: bbLowerSeries, rsi: rsiSeries, macdLine, signalLine, macdHist, sessions: sessionsSeries };

      // CROSSHAIR DYNAMIC LEGEND & SESSION
      chart.subscribeCrosshairMove((param) => {
        if (!param.time || !seriesRef.current?.candles) return;
        const data = param.seriesData.get(seriesRef.current.candles) as any;
        if (!data) return;
        
        const volume = param.seriesData.get(seriesRef.current.volume) as any;
        const vis = visibleIndicatorsRef.current;
        
        setLegendData({
          open: data.open, high: data.high, low: data.low, close: data.close,
          volume: volume?.value,
          ema20: vis.ema ? (param.seriesData.get(seriesRef.current.ema20) as any)?.value : undefined,
          ema50: vis.ema ? (param.seriesData.get(seriesRef.current.ema50) as any)?.value : undefined,
          ema200: vis.ema ? (param.seriesData.get(seriesRef.current.ema200) as any)?.value : undefined,
          vwap: vis.vwap !== false ? (param.seriesData.get(seriesRef.current.vwap) as any)?.value : undefined,
          rsi: vis.rsi ? (param.seriesData.get(seriesRef.current.rsi) as any)?.value : undefined,
          bbUpper: vis.bb ? (param.seriesData.get(seriesRef.current.bbUpper) as any)?.value : undefined,
          bbLower: vis.bb ? (param.seriesData.get(seriesRef.current.bbLower) as any)?.value : undefined,
          st: vis.st ? (param.seriesData.get(seriesRef.current.stSeries) as any)?.value : undefined,
          stColor: vis.st ? (param.seriesData.get(seriesRef.current.stSeries) as any)?.color : undefined,
          macd: vis.macd ? (param.seriesData.get(seriesRef.current.macdLine) as any)?.value : undefined,
          macdSig: vis.macd ? (param.seriesData.get(seriesRef.current.signalLine) as any)?.value : undefined,
          macdHist: vis.macd ? (param.seriesData.get(seriesRef.current.macdHist) as any)?.value : undefined,
          candleColor: data.close >= data.open ? '#26a69a' : '#ef5350',
          sessionName: getSessionName(param.time as number)
        });
      });

      // Initial Fetch
      updateData();
    };

    resizeObserver = new ResizeObserver(entries => {
      if (!entries[0]?.contentRect) return;
      const { width, height } = entries[0].contentRect;

      if (width > 0 && height > 0) {
        if (!chart) {
          // Initialize if not already done
          initChart(width, height);
        } else {
          // Resize if already exists
          chart.applyOptions({ width, height });
        }
      }
    });

    resizeObserver.observe(chartContainerRef.current);

    // Also try to init immediately if dimensions allow
    if (chartContainerRef.current && chartContainerRef.current.clientWidth > 0 && chartContainerRef.current.clientHeight > 0) {
      initChart(chartContainerRef.current.clientWidth, chartContainerRef.current.clientHeight);
    }

    const intervalId = setInterval(() => {
      if (chartInstanceRef.current) updateData();
    }, 5000);

    return () => {
      clearInterval(intervalId);
      if (resizeObserver) resizeObserver.disconnect();
      cleanupChart();
    };
  }, [symbol, interval]);


  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5, alignItems: 'center' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '15px' }}>
          <span style={{ fontWeight: 'bold', fontSize: '1.2rem' }}>{symbol} <span style={{ fontSize: '0.8rem', color: '#2962FF', backgroundColor: '#e3f2fd', padding: '2px 6px', borderRadius: '10px' }}>PRO V2</span></span>

          <div style={{ display: 'flex', backgroundColor: '#f0f0f0', borderRadius: '6px', padding: '3px' }}>
            <button
              onClick={() => setViewMode('FUTURES')}
              style={{
                border: 'none',
                background: viewMode === 'FUTURES' ? '#fff' : 'transparent',
                color: viewMode === 'FUTURES' ? '#2196F3' : '#666',
                padding: '4px 10px',
                borderRadius: '4px',
                cursor: 'pointer',
                fontWeight: 'bold',
                fontSize: '0.75rem',
                boxShadow: viewMode === 'FUTURES' ? '0 1px 2px rgba(0,0,0,0.1)' : 'none',
                transition: 'all 0.2s'
              }}
            >
              🚀 FUTURES
            </button>
            <button
              onClick={() => setViewMode('SPOT')}
              style={{
                border: 'none',
                background: viewMode === 'SPOT' ? '#fff' : 'transparent',
                color: viewMode === 'SPOT' ? '#FF9800' : '#666',
                padding: '4px 10px',
                borderRadius: '4px',
                cursor: 'pointer',
                fontWeight: 'bold',
                fontSize: '0.75rem',
                boxShadow: viewMode === 'SPOT' ? '0 1px 2px rgba(0,0,0,0.1)' : 'none',
                transition: 'all 0.2s'
              }}
            >
              🛒 SPOT
            </button>
          </div>

          {/* Bot Controls */}
          <div style={{ display: 'flex', gap: '8px', marginLeft: '15px', borderLeft: '1px solid #ccc', paddingLeft: '15px' }}>
            <button
              onClick={handleToggleBot}
              disabled={loadingAction}
              style={{
                backgroundColor: isBotActive ? '#e8f5e9' : '#ffebee',
                color: isBotActive ? '#2e7d32' : '#c62828',
                border: '1px solid',
                borderColor: isBotActive ? '#a5d6a7' : '#ef9a9a',
                borderRadius: '4px',
                padding: '4px 10px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer'
              }}
            >
              {isBotActive ? '🤖 BOT ON' : '💤 BOT OFF'}
            </button>

            <button
              onClick={handleToggleDayMode}
              disabled={loadingAction}
              style={{
                backgroundColor: isDayMode ? '#e3f2fd' : '#fff',
                color: isDayMode ? '#2196F3' : '#90a4ae',
                border: '1px solid',
                borderColor: isDayMode ? '#64b5f6' : '#cfd8dc',
                borderRadius: '4px',
                padding: '4px 10px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer'
              }}
              title="Activar Modo Intradía (Scalping 1m/5m)"
            >
              {isDayMode ? '☀️ DAY MODE' : '🌙 SWING MODE'}
            </button>

            <button
              onClick={handleToggleMorningShield}
              disabled={loadingAction}
              style={{
                backgroundColor: isMorningShield ? '#e8f5e9' : '#fff',
                color: isMorningShield ? '#4CAF50' : '#90a4ae',
                border: '1px solid',
                borderColor: isMorningShield ? '#81c784' : '#cfd8dc',
                borderRadius: '4px',
                padding: '4px 10px',
                fontSize: '0.75rem',
                fontWeight: 'bold',
                cursor: 'pointer'
              }}
              title="Activar Escudo de Ganancias / Protector Matutino"
            >
              {isMorningShield ? '🛡️ SHIELD ON' : '🛡️ SHIELD OFF'}
            </button>            <button
              onClick={() => handleManualTrade('LONG')}
              disabled={loadingAction}
              style={{ backgroundColor: '#00E676', color: '#fff', border: 'none', borderRadius: '4px', padding: '4px 8px', fontSize: '0.75rem', fontWeight: 'bold', cursor: 'pointer' }}
            >
              BUY/LONG
            </button>
            <button
              onClick={() => handleManualTrade('SHORT')}
              disabled={loadingAction}
              style={{ backgroundColor: '#FF1744', color: '#fff', border: 'none', borderRadius: '4px', padding: '4px 8px', fontSize: '0.75rem', fontWeight: 'bold', cursor: 'pointer' }}
            >
              SELL/SHORT
            </button>
          </div>
        </div>

        {errorMsg && <span style={{ marginLeft: 10, color: 'red', fontSize: '0.8rem' }}>{errorMsg}</span>}
        <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
          <div style={{ display: 'flex', gap: '5px' }}>
            {['1m', '5m', '15m'].map(tf => (
              <button key={tf} onClick={() => onIntervalChange(tf)} style={{ padding: '4px 8px', fontSize: '0.8rem', cursor: 'pointer', border: '1px solid #ccc', borderRadius: '4px', backgroundColor: interval === tf ? '#2962FF' : '#fff', color: interval === tf ? '#fff' : '#333', fontWeight: interval === tf ? 'bold' : 'normal' }}>{tf.toUpperCase()}</button>
            ))}
          </div>
          <div style={{ display: 'flex', gap: '5px', marginLeft: '10px' }}>
            {Object.entries(visibleIndicators).map(([key, isVisible]) => (
              <button key={key} onClick={() => toggleIndicator(key)} style={{ padding: '4px 8px', fontSize: '0.8rem', cursor: 'pointer', border: '1px solid #ccc', borderRadius: '4px', backgroundColor: isVisible ? '#4CAF50' : '#fff', color: isVisible ? '#fff' : '#333', fontWeight: isVisible ? 'bold' : 'normal' }}>{key.toUpperCase()}</button>
            ))}
          </div>
        </div>
      </div>

      <div style={{ flex: 'none', height: 500, width: "100%", position: 'relative', marginBottom: 0 }}>
        <ChartLegend data={legendData} />
        <div ref={chartContainerRef} style={{ width: '100%', height: '100%' }} />
      </div>
      <div style={{ marginTop: 0 }}>
        <SignalHistoryTable
          signals={signalHistory}
          highlightedId={highlightedSignalId}
          viewMode={viewMode}
          currentTicker={tickerData}
          onManualTrade={handleManualTrade}
        />
      </div>

    </div >
  );
}
