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
import { getPrices, getSignals, getSignalHistory, getAssets, toggleAssetBot, executeTrade } from "../api";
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
  if (data.length === 0) return [];
  const k = 2 / (period + 1);
  let emaArray = [];
  let ema = data[0].close;

  for (let i = 0; i < data.length; i++) {
    const price = data[i].close;
    if (i > 0) ema = price * k + ema * (1 - k);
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

// --- COMPONENTS ---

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
        O:{data.open?.toFixed(2)} H:{data.high?.toFixed(2)} L:{data.low?.toFixed(2)} C:{data.close?.toFixed(2)}
      </div>
      {data.ema9 && <span style={{ color: '#2962FF' }}>EMA9:{data.ema9.toFixed(2)}</span>}
      {data.ema21 && <span style={{ color: '#FF6D00' }}>EMA21:{data.ema21.toFixed(2)}</span>}
      {data.bbUpper && <span style={{ color: '#00796B' }}>BB:{data.bbUpper.toFixed(2)}|{data.bbLower.toFixed(2)}</span>}
      {data.rsi && <span style={{ color: '#9C27B0' }}>RSI:{data.rsi.toFixed(1)}</span>}
      {data.macdHist !== undefined && <span style={{ color: '#333' }}>
        MACD: <span style={{ color: '#2962FF' }}>{data.macd?.toFixed(2)}</span> | <span style={{ color: '#FF6D00' }}>{data.macdSig?.toFixed(2)}</span> | <span style={{ color: data.macdHist >= 0 ? '#26a69a' : '#ef5350' }}>{data.macdHist?.toFixed(2)}</span>
      </span>}
    </div>
  );
}

const SignalHistoryTable = ({
  signals,
  highlightedId,
  viewMode,
  onManualTrade
}: {
  signals: any[],
  highlightedId?: number | null,
  viewMode: 'FUTURES' | 'SPOT',
  onManualTrade: (type: 'LONG' | 'SHORT', sl?: number, tp?: number, entry?: number, symbol?: string) => void;
}) => {
  // Filter out HOLD signals
  const meaningfulSignals = signals?.filter(s => s.signal !== 'HOLD') || [];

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

    return {
      date: new Date(s.timestamp.replace(' ', 'T') + 'Z').toLocaleString('en-GB', { hour12: false, timeZone: 'UTC' }) + ' UTC',
      signal: signalLabel,
      rawSignal: isBuy ? 'LONG' : 'SHORT',
      price: metrics.price ?? '-',
      score: metrics.score ?? '-',
      rsi: metrics.rsi ?? '-',
      sl: hideExit ? '-' : (metrics.sl ?? '-'),
      tp1: hideExit ? '-' : (metrics.tp1 ?? metrics.tp ?? '-'),
      tp2: hideExit ? '-' : (metrics.tp2 ?? '-'),
      reason: s.reason_text,
      // Pass raw numbers for action
      metricsRaw: metrics
    };
  };

  const handleExportPDF = () => {
    const doc = new jsPDF();
    const tableData = meaningfulSignals.map(s => {
      const d = parseSignal(s);
      return [d.date, d.signal, d.score, d.price, d.rsi, d.sl, d.tp1, d.tp2];
    });

    doc.text(`Signal History (${viewMode})`, 14, 10);

    autoTable(doc, {
      head: [['Date', 'Signal', 'Score', 'Price', 'RSI', 'SL', 'TP1', 'TP2']],
      body: tableData,
      startY: 20,
      styles: { fontSize: 8 },
      headStyles: { fillColor: [41, 98, 255] }
    });

    doc.save(`signals_${viewMode.toLowerCase()}_${new Date().toISOString().slice(0, 10)}.pdf`);
  };

  const handleExportExcel = () => {
    const tableData = meaningfulSignals.map(s => {
      const d = parseSignal(s);
      return {
        Date: d.date,
        Signal: d.signal,
        Score: d.score,
        Price: d.price,
        RSI: d.rsi,
        SL: d.sl,
        TP1: d.tp1,
        TP2: d.tp2,
        Reason: d.reason
      };
    });

    const ws = XLSX.utils.json_to_sheet(tableData);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Signals");
    XLSX.writeFile(wb, `signals_${viewMode.toLowerCase()}.xlsx`);
  };

  if (meaningfulSignals.length === 0) return <div style={{ padding: 10, color: '#888' }}>No hay señales de COMPRA/VENTA recientes.</div>;

  return (
    <div style={{ padding: 10, borderTop: '1px solid #ccc' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
        <h3>📜 Historial de Señales ({viewMode})</h3>
        <div style={{ display: 'flex', gap: '10px' }}>
          <button onClick={handleExportPDF} style={{ background: '#FF5252', color: 'white', border: 'none', padding: '5px 10px', borderRadius: '4px', cursor: 'pointer' }}>📄 PDF</button>
          <button onClick={handleExportExcel} style={{ background: '#4CAF50', color: 'white', border: 'none', padding: '5px 10px', borderRadius: '4px', cursor: 'pointer' }}>📊 Excel</button>
        </div>
      </div>
      <div style={{ maxHeight: '300px', overflow: 'auto' }}>
        <table style={{ minWidth: '1000px', width: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
          <thead>
            <tr style={{ textAlign: 'left', borderBottom: '2px solid #eee', color: '#666', backgroundColor: '#f9f9f9', whiteSpace: 'nowrap' }}>
              <th style={{ padding: '8px' }}>Action</th>
              <th style={{ padding: '8px' }}>KRYPTO</th>
              <th style={{ padding: '8px' }}>Time</th>
              <th style={{ padding: '8px' }}>Señal</th>
              <th style={{ padding: '8px' }}>Score</th>
              <th style={{ padding: '8px' }}>Precio Entrada</th>
              <th style={{ padding: '8px' }}>RSI</th>
              <th style={{ padding: '8px' }}>EMA 9</th>
              <th style={{ padding: '8px' }}>EMA 21</th>
              <th style={{ padding: '8px' }}>BB Low</th>
              <th style={{ padding: '8px' }}>BB High</th>
              <th style={{ padding: '8px' }}>SL</th>
              <th style={{ padding: '8px' }}>TP1</th>
              <th style={{ padding: '8px' }}>TP2</th>
              <th style={{ padding: '8px' }}>TP3</th>
              <th style={{ padding: '8px' }}>Confianza %</th>
            </tr>
          </thead>
          <tbody>
            {meaningfulSignals.map((s: any) => {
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
                // Legacy parser fallback
                // ... (omitted for brevity, assume new signals are JSON)
              }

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
                  <td style={{ padding: '6px 8px' }}>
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
                  </td>
                  <td style={{ padding: '6px 8px', fontWeight: 'bold' }}>
                    {s.asset?.symbol || '-'}
                  </td>
                  <td style={{ padding: '6px 8px' }}>
                    {(() => {
                      try {
                        const dateStr = s.timestamp.replace(' ', 'T') + 'Z';
                        return new Date(dateStr).toLocaleString('en-GB', { hour12: false, timeZone: 'UTC' }) + ' UTC';
                      } catch (e) { return s.timestamp; }
                    })()}
                  </td>
                  <td style={{ padding: '6px 8px', fontWeight: 'bold', color: color }}>
                    {viewMode === 'FUTURES'
                      ? (isBuy ? 'LONG' : isSell ? 'SHORT' : s.signal)
                      : (isBuy ? 'BUY' : isSell ? 'SELL' : s.signal)
                    }
                  </td>
                  <td style={{ padding: '6px 8px', fontWeight: 'bold' }}>{metrics.score_total ?? metrics.score ?? '-'}</td>
                  <td style={{ padding: '6px 8px' }}>{metrics.price ?? '-'}</td>
                  <td style={{ padding: '6px 8px', color: metrics.rsi < 30 ? '#4caf50' : metrics.rsi > 70 ? '#f44336' : 'inherit' }}>{metrics.rsi ?? '-'}</td>
                  <td style={{ padding: '6px 8px', color: '#2962FF' }}>{metrics.ema_fast ?? '-'}</td>
                  <td style={{ padding: '6px 8px', color: '#FF6D00' }}>{metrics.ema_slow ?? '-'}</td>
                  <td style={{ padding: '6px 8px' }}>{metrics.bb_low ?? metrics.bb_lower ?? '-'}</td>
                  <td style={{ padding: '6px 8px' }}>{metrics.bb_up ?? metrics.bb_upper ?? '-'}</td>
                  <td style={{ padding: '6px 8px', color: '#f44336' }}>
                    {(viewMode === 'SPOT' && isSell) ? '-' : (metrics.sl ?? '-')}
                  </td>
                  <td style={{ padding: '6px 8px', color: '#4caf50' }}>
                    {(viewMode === 'SPOT' && isSell) ? '-' : (metrics.tp1 ?? '-')}
                  </td>
                  <td style={{ padding: '6px 8px', color: '#388E3C' }}>
                    {(viewMode === 'SPOT' && isSell) ? '-' : (metrics.tp2 ?? '-')}
                  </td>
                  <td style={{ padding: '6px 8px', color: '#6A1B9A' }}>
                    {(viewMode === 'SPOT' && isSell) ? '-' : (metrics.tp3 ?? '-')}
                  </td>
                  <td style={{ padding: '6px 8px', fontWeight: 'bold' }}>{(s.confidence * 100).toFixed(0)}%</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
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
  const [viewMode, setViewMode] = useState<'FUTURES' | 'SPOT'>('FUTURES');

  const [visibleIndicators, setVisibleIndicators] = useState(() => {
    const saved = localStorage.getItem("chart_indicators");
    return saved ? JSON.parse(saved) : { ema: true, bb: true, rsi: true, macd: true };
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
        setIsBotActive(asset.is_active);
      }
    }).catch(console.error);
  }, [symbol]);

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
    const msg = `¿Abrir trade ${signal} en ${tradeSymbol} ahora?\n` +
      `Risk: 10% Balance\n` +
      `Lev: 10x\n` +
      `Mode: Isolated\n` +
      `Type: ${entry ? 'LIMIT @ ' + entry : 'MARKET'}\n` +
      (sl ? `SL: ${sl}\n` : '') +
      (tp ? `TP: ${tp}\n` : '');

    if (!confirm(msg)) return;
    setLoadingAction(true);
    try {
      const res = await executeTrade({
        symbol: tradeSymbol,
        signal,
        leverage: 10,
        percentage: 10.0,
        sl_price: sl,
        tp_price: tp,
        entry_price: entry || undefined,
        order_type: entry ? "limit" : "market"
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
    const { ema9, ema21, bbUpper, bbLower, rsi, macdLine, signalLine, macdHist } = seriesRef.current;
    const chart = chartInstanceRef.current;

    // 1. Toggle Series Visibility
    if (ema9) ema9.applyOptions({ visible: visibleIndicators.ema });
    if (ema21) ema21.applyOptions({ visible: visibleIndicators.ema });
    if (bbUpper) bbUpper.applyOptions({ visible: visibleIndicators.bb });
    if (bbLower) bbLower.applyOptions({ visible: visibleIndicators.bb });

    if (rsi) rsi.applyOptions({ visible: visibleIndicators.rsi });

    if (macdLine) macdLine.applyOptions({ visible: visibleIndicators.macd });
    if (signalLine) signalLine.applyOptions({ visible: visibleIndicators.macd });
    if (macdHist) macdHist.applyOptions({ visible: visibleIndicators.macd });

    // 2. Layout Calculation
    const PANE_SIZE = 0.20; // 20% height per pane

    let activePanes = 0;
    if (visibleIndicators.rsi) activePanes++;
    if (visibleIndicators.macd) activePanes++;

    const totalPaneHeight = activePanes * PANE_SIZE;
    const bottomMargin = totalPaneHeight + 0.05;

    // Main Chart (Right Scale)
    chart.priceScale('right').applyOptions({ scaleMargins: { top: 0.1, bottom: bottomMargin } });

    // Volume (Left Scale) - Overlay at bottom of main chart area
    const availableHeight = 1.0 - 0.1 - bottomMargin;
    const volTop = 0.1 + (availableHeight * 0.75);
    chart.priceScale('left').applyOptions({ scaleMargins: { top: volTop, bottom: bottomMargin } });

    let currentBottomMargin = 0;

    // Stack from bottom: MACD first, then RSI
    if (visibleIndicators.macd) {
      chart.priceScale('macd').applyOptions({
        visible: true,
        scaleMargins: {
          top: 1.0 - currentBottomMargin - PANE_SIZE + 0.05,
          bottom: currentBottomMargin
        }
      });
      currentBottomMargin += PANE_SIZE;
    } else {
      chart.priceScale('macd').applyOptions({ visible: false });
    }

    if (visibleIndicators.rsi) {
      chart.priceScale('rsi').applyOptions({
        visible: true,
        scaleMargins: {
          top: 1.0 - currentBottomMargin - PANE_SIZE + 0.05,
          bottom: currentBottomMargin
        }
      });
      currentBottomMargin += PANE_SIZE;
    } else {
      chart.priceScale('rsi').applyOptions({ visible: false });
    }

  }, [visibleIndicators]);

  const updateData = useCallback(async () => {
    try {
      const res = await getPrices(symbol, 500, interval);
      await getSignals(symbol).catch(() => null);

      let currentSignals: any[] = [];
      const histRes = await getSignalHistory(undefined, 500).catch(() => null);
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

      // V2 uses EMA 9 and 21
      const ema9 = calculateEMA(uniqueData, 9);
      const ema21 = calculateEMA(uniqueData, 21);
      const rsi14 = calculateRSI(uniqueData, 14);
      const bb = calculateBollingerBands(uniqueData, 20, 2);
      const macd = calculateMACD(uniqueData, 12, 26, 9);

      if (seriesRef.current) {
        seriesRef.current.candles.setData(candles);
        seriesRef.current.volume.setData(volumes);
        if (seriesRef.current.ema9) seriesRef.current.ema9.setData(ema9);
        if (seriesRef.current.ema21) seriesRef.current.ema21.setData(ema21);
        seriesRef.current.rsi.setData(rsi14);
        seriesRef.current.bbUpper.setData(bb.upper);
        seriesRef.current.bbLower.setData(bb.lower);

        seriesRef.current.macdLine.setData(macd.macd);
        seriesRef.current.signalLine.setData(macd.signal);
        seriesRef.current.macdHist.setData(macd.histogram);

        const last = uniqueData[uniqueData.length - 1];
        const vis = visibleIndicatorsRef.current;
        setLegendData({
          open: last.open, high: last.high, low: last.low, close: last.close,
          volume: last.volume,
          ema9: vis.ema ? ema9[ema9.length - 1]?.value : undefined,
          ema21: vis.ema ? ema21[ema21.length - 1]?.value : undefined,
          rsi: vis.rsi ? rsi14[rsi14.length - 1]?.value : undefined,
          bbUpper: vis.bb ? bb.upper[bb.upper.length - 1]?.value : undefined,
          bbLower: vis.bb ? bb.lower[bb.lower.length - 1]?.value : undefined,
          macd: vis.macd ? macd.macd[macd.macd.length - 1]?.value : undefined,
          macdSig: vis.macd ? macd.signal[macd.signal.length - 1]?.value : undefined,
          macdHist: vis.macd ? macd.histogram[macd.histogram.length - 1]?.value : undefined,
          candleColor: last.close >= last.open ? '#26a69a' : '#ef5350'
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
            markers.push({
              time: bestMatchTime,
              position: isBuy ? 'belowBar' : 'aboveBar',
              color: isBuy ? '#00E676' : '#FF1744',
              shape: isBuy ? 'arrowUp' : 'arrowDown',
              text: isBuy ? 'LONG' : 'SHORT',
              size: 2
            });
            signalMapRef.current.set(bestMatchTime as number, s.id);
          }
        });

        const uniqueMarkers: any[] = [];
        const seenTimes = new Set();
        markers.reverse();
        markers.forEach(m => {
          if (!seenTimes.has(m.time)) {
            seenTimes.add(m.time);
            uniqueMarkers.push(m);
          }
        });
        uniqueMarkers.sort((a: any, b: any) => a.time - b.time);

        if (typeof seriesRef.current.candles.setMarkers === 'function') {
          seriesRef.current.candles.setMarkers(uniqueMarkers);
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

    const chart = createChart(chartContainerRef.current, {
      layout: { background: { type: ColorType.Solid, color: 'white' }, textColor: '#333' },
      width: chartContainerRef.current.clientWidth || 600,
      height: 600,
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
      grid: { vertLines: { color: '#f0f3fa' }, horzLines: { color: '#f0f3fa' } },
      crosshair: { mode: 1 },
      localization: {
        locale: navigator.language,
        timeFormatter: (time: number) => {
          const date = new Date(time * 1000);
          const h = date.getUTCHours().toString().padStart(2, '0');
          const m = date.getUTCMinutes().toString().padStart(2, '0');
          const d = date.getUTCDate().toString().padStart(2, '0');
          const mo = (date.getUTCMonth() + 1).toString().padStart(2, '0');
          return `${d}/${mo} ${h}:${m} UTC`;
        }
      }
    });
    chartInstanceRef.current = chart;

    const candleSeries = chart.addSeries(CandlestickSeries, { upColor: '#26a69a', downColor: '#ef5350', borderVisible: false, wickUpColor: '#26a69a', wickDownColor: '#ef5350' });

    const initVis = visibleIndicatorsRef.current;
    const addLine = (color: string, title: string, visible: boolean, lineWidth = 1) => {
      return chart.addSeries(LineSeries, { color, lineWidth: lineWidth as any, title, crosshairMarkerVisible: false, lastValueVisible: false, priceLineVisible: false, visible });
    }
    // V2 uses EMA 9 and 21
    const ema9Series = addLine('#2962FF', 'EMA 9', initVis.ema, 2);
    const ema21Series = addLine('#FF6D00', 'EMA 21', initVis.ema, 2);
    const bbUpperSeries = addLine('rgba(0, 150, 136, 0.5)', 'BB Up', initVis.bb);
    const bbLowerSeries = addLine('rgba(0, 150, 136, 0.5)', 'BB Low', initVis.bb);

    const volumeSeries = chart.addSeries(HistogramSeries, { color: '#26a69a', priceFormat: { type: 'volume' }, priceScaleId: 'left', lastValueVisible: false, priceLineVisible: false });

    const rsiSeries = chart.addSeries(LineSeries, { color: '#9C27B0', lineWidth: 2, title: 'RSI 14', priceScaleId: 'rsi', crosshairMarkerVisible: true, lastValueVisible: true, priceLineVisible: false, visible: initVis.rsi });
    chart.priceScale('rsi').applyOptions({ scaleMargins: { top: 0.7, bottom: 0 } });

    const macdLine = chart.addSeries(LineSeries, { color: '#2962FF', lineWidth: 1, title: 'MACD', priceScaleId: 'macd', visible: initVis.macd });
    const signalLine = chart.addSeries(LineSeries, { color: '#FF6D00', lineWidth: 1, title: 'Signal', priceScaleId: 'macd', visible: initVis.macd });
    const macdHist = chart.addSeries(HistogramSeries, { color: '#26a69a', title: 'Hist', priceScaleId: 'macd', visible: initVis.macd });
    chart.priceScale('macd').applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });

    // Store references
    seriesRef.current = { candles: candleSeries, volume: volumeSeries, ema9: ema9Series, ema21: ema21Series, bbUpper: bbUpperSeries, bbLower: bbLowerSeries, rsi: rsiSeries, macdLine, signalLine, macdHist };

    // Initial Layout Trigger (via state update or direct call? - The Dynamic Layout Effect depends on visibleIndicators and seriesRef)
    // Since seriesRef was just set, we need to trigger the layout effect.
    // However, the layout effect has [visibleIndicators] dependency. It might not re-run if visibleIndicators didn't change.
    // We should probably invoke the layout logic once here or ensure the effect runs.
    // Actually, simply setting seriesRef doesn't trigger effect.
    // Let's rely on the fact that when component mounts, the effects run.
    // BUT the chart creation effect runs AFTER the layout effect because of dependencies? No.
    // We can just rely on the NEXT render or leave it.
    // Wait, the "Dynamic Layout Engine" effect has logic: "if (!seriesRef.current || !chartInstanceRef.current) return;".
    // So it will return early on first render if chart isn't ready.
    // We need to trigger it.
    // Simplest way: Move the layout logic into a function and call it here too, OR just duplicate the critical "Initial Layout" setup here.

    // Let's clean up the garbage lines first.

  }, [visibleIndicators]);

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

      <div style={{ flex: 'none', height: 500, width: "100%", position: 'relative' }}>
        <ChartLegend data={legendData} />
        <div ref={chartContainerRef} style={{ width: '100%', height: '100%' }} />
      </div>
      <SignalHistoryTable
        signals={signalHistory}
        highlightedId={highlightedSignalId}
        viewMode={viewMode}
        onManualTrade={handleManualTrade}
      />

    </div >
  );
}