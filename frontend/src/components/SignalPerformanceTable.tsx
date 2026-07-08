import React, { useEffect, useState } from 'react';
import { getAssets } from '../api';

interface PerformanceRow {
    signal_id: number;
    symbol: string;
    signal_type: string;
    execution_type: string; // "DAY_MODE" | "STANDARD" | "BLOCKED"
    entry_price: number;
    highest_price: number;
    lowest_price: number;
    current_price: number;
    mfe_pct: number;
    mae_pct: number;
    outcome: string;
    status: string;
    closed_at: string | null;
    entry_time: string;
    sl_price: number;
    tp1_price: number;
    tp2_price: number;
    tp3_price: number;
    position_size_usd: number;
    okx_order_id: string | null;
    origin: string | null; // NEW: Alpha or Trend origin
}

const SignalPerformanceTable: React.FC = () => {
    const [data, setData] = useState<PerformanceRow[]>([]);
    const [loading, setLoading] = useState(true);
    const [assets, setAssets] = useState<string[]>([]);
    const [cryptoFilter, setCryptoFilter] = useState<string>(() => {
        try {
            return localStorage.getItem('performance_crypto_filter') || 'ALL';
        } catch {
            return 'ALL';
        }
    });

    // State for visible columns (persisted in localStorage)
    const [visibleColumns, setVisibleColumns] = useState<Record<string, boolean>>(() => {
        const defaults = {
            id: true, time: true, asset: true, origin: true, signal: true, type: true,
            entry: true, sl: true, tp1: false, tp2: true, tp3: true,
            current: true, long: true, short: true,
            invest: true, pnl: true, status: true, outcome: true
        };
        const saved = localStorage.getItem('signalTable_visibleColumns_v2'); // Changed key to force reset defaults
        if (saved) {
            try {
                const parsed = JSON.parse(saved);
                return { ...defaults, ...parsed };
            } catch { return defaults; }
        }
        return defaults;
    });
    const [showConfig, setShowConfig] = useState(false);

    useEffect(() => {
        localStorage.setItem('signalTable_visibleColumns_v2', JSON.stringify(visibleColumns));
    }, [visibleColumns]);

    const toggleColumn = (key: string) => {
        setVisibleColumns(prev => ({ ...prev, [key]: !prev[key] }));
    };

    const fetchAssets = async () => {
        try {
            const res = await getAssets();
            const symbols = Array.isArray(res?.data)
                ? res.data
                    .map((a: any) => String(a?.symbol || '').toUpperCase())
                    .filter((s: string) => s.length > 0)
                : [];
            const uniq = Array.from(new Set(symbols)).sort();
            setAssets(uniq);
        } catch (error) {
            console.error("Error fetching assets:", error);
            setAssets([]);
        }
    };

    const fetchData = async () => {
        try {
            const params = new URLSearchParams({ limit: '100' });
            if (cryptoFilter && cryptoFilter !== 'ALL') {
                params.set('symbol', cryptoFilter);
            }
            const res = await fetch(`http://localhost:8000/signals/performance?${params.toString()}`);
            if (res.ok) {
                const json = await res.json();
                setData(json);
            }
        } catch (error) {
            console.error("Error fetching performance:", error);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        fetchAssets();
    }, []);

    useEffect(() => {
        try {
            localStorage.setItem('performance_crypto_filter', cryptoFilter);
        } catch {
            // no-op (SSR/privacy mode)
        }
    }, [cryptoFilter]);

    useEffect(() => {
        setLoading(true);
        fetchData();
        const interval = setInterval(fetchData, 10000); // Poll every 10s
        return () => clearInterval(interval);
    }, [cryptoFilter]);

    const formatPct = (val: number) => {
        if (val === undefined || val === null) return <span style={{ color: '#999' }}>-</span>;
        return <span>{val.toFixed(2)}%</span>;
    };

    const formatPrice = (val: number) => {
        if (!val) return '-';
        return val.toLocaleString('en-US', { minimumFractionDigits: 4 });
    };

    const getStatusStyle = (status: string) => {
        if (status === 'ACTIVE') {
            return { color: '#2962FF', fontWeight: 'bold' }; // Blue
        }
        return { color: '#666' };
    };

    const getOutcomeStyle = (outcome: string) => {
        if (outcome === 'TP_HIT') return { backgroundColor: '#e8f5e9', color: '#2e7d32', padding: '2px 6px', borderRadius: '4px', border: '1px solid #c8e6c9', fontSize: '0.75rem', fontWeight: 'bold' };
        if (outcome === 'SL_HIT') return { backgroundColor: '#ffebee', color: '#c62828', padding: '2px 6px', borderRadius: '4px', border: '1px solid #ffcdd2', fontSize: '0.75rem', fontWeight: 'bold' };
        if (outcome === 'TIMEOUT') return { backgroundColor: '#fff3e0', color: '#ef6c00', padding: '2px 6px', borderRadius: '4px', border: '1px solid #ffe0b2', fontSize: '0.75rem' };
        if (outcome === 'TREND_GUARD') return { backgroundColor: '#fff3e0', color: '#FF9800', padding: '2px 6px', borderRadius: '4px', border: '1px solid #ffe0b2', fontSize: '0.75rem', fontWeight: 'bold' };
        return {};
    };

    const formatTime = (isoString: string) => {
        if (!isoString) return '-';
        const dObj = new Date(isoString.replace(' ', 'T') + 'Z');
        return `${dObj.getUTCDate().toString().padStart(2, '0')}/${(dObj.getUTCMonth() + 1).toString().padStart(2, '0')}/${dObj.getUTCFullYear()} ${dObj.getUTCHours().toString().padStart(2, '0')}:${dObj.getUTCMinutes().toString().padStart(2, '0')} UTC`;
    };

    const symbolOptions = Array.from(
        new Set([
            ...assets,
            ...data.map((row) => String(row.symbol || '').toUpperCase()).filter(Boolean),
        ])
    ).sort();

    return (
        <div style={{ padding: '20px', backgroundColor: 'white', borderRadius: '8px', boxShadow: '0 1px 3px rgba(0,0,0,0.1)', position: 'relative' }}>

            {/* Config Modal */}
            {showConfig && (
                <div style={{
                    position: 'absolute', top: '50px', right: '20px', zIndex: 10,
                    backgroundColor: 'white', border: '1px solid #ddd', padding: '15px',
                    borderRadius: '8px', boxShadow: '0 4px 12px rgba(0,0,0,0.15)', minWidth: '200px'
                }}>
                    <h4 style={{ margin: '0 0 10px 0', fontSize: '0.9rem', color: '#333' }}>Columnas Visibles</h4>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', maxHeight: '300px', overflowY: 'auto' }}>
                        {Object.entries(visibleColumns).map(([key, val]) => (
                            <label key={key} style={{ display: 'flex', alignItems: 'center', fontSize: '0.85rem', cursor: 'pointer' }}>
                                <input
                                    type="checkbox"
                                    checked={val}
                                    onChange={() => toggleColumn(key)}
                                    style={{ marginRight: '8px' }}
                                />
                                {key.toUpperCase()}
                            </label>
                        ))}
                    </div>
                    <button
                        onClick={() => setShowConfig(false)}
                        style={{ marginTop: '10px', width: '100%', padding: '5px', background: '#f5f5f5', border: '1px solid #ccc', borderRadius: '4px', cursor: 'pointer' }}
                    >
                        Cerrar
                    </button>
                </div>
            )}

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '15px' }}>
                <h2 style={{ margin: 0, fontSize: '1.25rem', color: '#333' }}>📊 Signal Performance Tracker</h2>
                <div style={{ display: 'flex', gap: '10px' }}>
                    <select
                        value={cryptoFilter}
                        onChange={(e) => setCryptoFilter(e.target.value)}
                        style={{
                            border: '1px solid #ddd',
                            padding: '6px 10px',
                            borderRadius: '4px',
                            backgroundColor: '#fff',
                            fontSize: '0.85rem',
                            cursor: 'pointer',
                        }}
                        title="Filtrar por crypto"
                    >
                        <option value="ALL">Crypto: ALL</option>
                        {symbolOptions.map((sym) => (
                            <option key={sym} value={sym}>
                                Crypto: {sym}
                            </option>
                        ))}
                    </select>
                    <button
                        onClick={() => setShowConfig(!showConfig)}
                        style={{ background: '#fff', border: '1px solid #ddd', padding: '6px 12px', borderRadius: '4px', cursor: 'pointer', fontSize: '1rem' }}
                        title="Configurar Columnas"
                    >
                        ⚙️
                    </button>
                    <button
                        onClick={fetchData}
                        style={{ background: '#f5f5f5', border: '1px solid #ddd', padding: '6px 12px', borderRadius: '4px', cursor: 'pointer', fontSize: '0.85rem' }}
                    >
                        🔄 Refresh
                    </button>
                </div>
            </div>

            <div style={{ overflowX: 'auto' }}>
                <table style={{ minWidth: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
                    <thead>
                        <tr style={{ textAlign: 'left', borderBottom: '2px solid #eee', color: '#666', backgroundColor: '#f9f9f9', whiteSpace: 'nowrap' }}>
                            {visibleColumns.id && <th style={{ padding: '10px' }}>ID</th>}
                            {visibleColumns.time && <th style={{ padding: '10px' }}>Time</th>}
                            {visibleColumns.asset && <th style={{ padding: '10px' }}>Asset</th>}
                            {visibleColumns.origin && <th style={{ padding: '10px' }}>Origin</th>}
                            {visibleColumns.signal && <th style={{ padding: '10px' }}>Signal</th>}
                            {visibleColumns.type && <th style={{ padding: '10px' }}>Strategy</th>}
                            {visibleColumns.entry && <th style={{ padding: '10px', textAlign: 'right' }}>Entry</th>}
                            {visibleColumns.sl && <th style={{ padding: '10px', textAlign: 'right', color: '#ef5350' }}>SL</th>}
                            {visibleColumns.tp1 && <th style={{ padding: '10px', textAlign: 'right', color: '#757575' }}>TP1</th>}
                            {visibleColumns.tp2 && <th style={{ padding: '10px', textAlign: 'right', color: '#4caf50' }}>TP2</th>}
                            {visibleColumns.tp3 && <th style={{ padding: '10px', textAlign: 'right', color: '#757575' }}>TP3</th>}
                            {visibleColumns.current && <th style={{ padding: '10px', textAlign: 'right' }}>Current Price</th>}
                            {visibleColumns.long && <th style={{ padding: '10px', textAlign: 'right' }}>Precio LONG</th>}
                            {visibleColumns.short && <th style={{ padding: '10px', textAlign: 'right' }}>Precio SHORT</th>}
                            {visibleColumns.invest && <th style={{ padding: '10px', textAlign: 'right' }}>Inversión</th>}
                            {visibleColumns.pnl && <th style={{ padding: '10px', textAlign: 'right' }}>Max PnL ($)</th>}
                            {visibleColumns.status && <th style={{ padding: '10px', textAlign: 'center' }}>Status</th>}
                            {visibleColumns.outcome && <th style={{ padding: '10px', textAlign: 'center' }}>Outcome</th>}
                        </tr>
                    </thead>
                    <tbody>
                        {loading && data.length === 0 ? (
                            <tr><td colSpan={18} style={{ padding: '20px', textAlign: 'center', color: '#888' }}>Loading metrics...</td></tr>
                        ) : data.map((row) => {
                            const isLong = row.signal_type.includes('LONG');
                            const typeColor = isLong ? '#2e7d32' : '#c62828'; // Green : Red

                            return (
                                <tr key={row.signal_id} style={{ borderBottom: '1px solid #f0f0f0', transition: 'background-color 0.2s', whiteSpace: 'nowrap' }}>
                                    {visibleColumns.id && <td style={{ padding: '8px 10px', color: '#888' }}>#{row.signal_id}</td>}
                                    {visibleColumns.time && <td style={{ padding: '8px 10px', color: '#333' }}>{formatTime(row.entry_time)}</td>}
                                    {visibleColumns.asset && <td style={{ padding: '8px 10px', fontWeight: 'bold', color: '#333' }}>{row.symbol}</td>}

                                    {visibleColumns.origin && <td style={{ padding: '8px 10px' }}>
                                        <span style={{
                                            backgroundColor: row.origin?.includes('ALPHA') ? '#f3e5f5' : '#f5f5f5',
                                            color: row.origin?.includes('ALPHA') ? '#7b1fa2' : '#666',
                                            padding: '2px 6px', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 'bold'
                                        }}>
                                            {row.origin || 'TREND'}
                                        </span>
                                    </td>}

                                    {visibleColumns.signal && <td style={{ padding: '8px 10px', fontWeight: 'bold', color: typeColor }}>
                                        {row.signal_type.replace('ENTRY_', '')}
                                    </td>}

                                    {visibleColumns.type && <td style={{ padding: '8px 10px' }}>
                                        {(() => {
                                            let et = String(row.execution_type || 'SWING_MODE');
                                            if (et === 'STANDARD') et = 'SWING_MODE'; // Legacy mapping
                                            const etUpper = et.toUpperCase();

                                            let label = et;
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

                                            // Show indicator if Order ID exists
                                            const hasOrder = !!row.okx_order_id;

                                            return (
                                                <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                                                    <span style={{ backgroundColor: bg, color: color, padding: '2px 6px', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 'bold', border: `1px solid ${color}33` }}>{label}</span>
                                                    {hasOrder && (
                                                        <span title={`Orden enviada a OKX: ${row.okx_order_id}`} style={{ fontSize: '0.8rem', cursor: 'help' }}>🚀</span>
                                                    )}
                                                </div>
                                            );
                                        })()}
                                    </td>}


                                    {visibleColumns.entry && <td style={{ padding: '8px 10px', textAlign: 'right', fontFamily: 'monospace' }}>
                                        {formatPrice(row.entry_price)}
                                    </td>}

                                    {visibleColumns.sl && <td style={{ padding: '8px 10px', textAlign: 'right', fontFamily: 'monospace', color: '#ef5350' }}>
                                        {formatPrice(row.sl_price)}
                                    </td>}
                                    {visibleColumns.tp1 && <td style={{ padding: '8px 10px', textAlign: 'right', fontFamily: 'monospace', color: '#757575' }}>
                                        {formatPrice(row.tp1_price)}
                                    </td>}
                                    {visibleColumns.tp2 && <td style={{ padding: '8px 10px', textAlign: 'right', fontFamily: 'monospace', color: '#2e7d32', fontWeight: 'bold' }}>
                                        {formatPrice(row.tp2_price)}
                                    </td>}
                                    {visibleColumns.tp3 && <td style={{ padding: '8px 10px', textAlign: 'right', fontFamily: 'monospace', color: '#757575' }}>
                                        {formatPrice(row.tp3_price)}
                                    </td>}

                                    {visibleColumns.current && <td style={{ padding: '8px 10px', textAlign: 'right', fontFamily: 'monospace', fontWeight: 'bold' }}>
                                        {formatPrice(row.current_price)}
                                    </td>}

                                    {visibleColumns.long && <td style={{ padding: '8px 10px', textAlign: 'right', color: '#2e7d32' }}>{formatPrice(row.highest_price)}</td>}
                                    {visibleColumns.short && <td style={{ padding: '8px 10px', textAlign: 'right', color: '#bf360c' }}>{formatPrice(row.lowest_price)}</td>}

                                    {/* Investment */}
                                    {visibleColumns.invest && <td style={{ padding: '8px 10px', textAlign: 'right' }}>
                                        {row.position_size_usd > 0 ? (
                                            <span style={{ fontWeight: 'bold' }}>${formatPrice(row.position_size_usd)}</span>
                                        ) : (
                                            <span title="Simulado (Base $100)" style={{ color: '#999', fontStyle: 'italic' }}>$100*</span>
                                        )}
                                    </td>}

                                    {/* Max PnL Calculation */}
                                    {visibleColumns.pnl && <td style={{ padding: '8px 10px', textAlign: 'right', fontWeight: 'bold' }}>
                                        {(() => {
                                            const realInvestment = row.position_size_usd > 0 ? row.position_size_usd : 100;
                                            let pnl = 0;
                                            if (row.entry_price > 0) {
                                                if (isLong && row.highest_price > 0) {
                                                    pnl = ((row.highest_price - row.entry_price) / row.entry_price) * realInvestment * 10;
                                                } else if (!isLong && row.lowest_price > 0) {
                                                    pnl = ((row.entry_price - row.lowest_price) / row.entry_price) * realInvestment * 10;
                                                }
                                            }
                                            const color = pnl >= 0 ? '#2e7d32' : '#c62828';
                                            return <span style={{ color }}>{pnl > 0 ? '+' : ''}{formatPrice(pnl)}</span>;
                                        })()}
                                    </td>}

                                    {visibleColumns.status && <td style={{ padding: '8px 10px', textAlign: 'center' }}>
                                        <span style={getStatusStyle(row.status)}>{row.status}</span>
                                    </td>}
                                    {visibleColumns.outcome && <td style={{ padding: '8px 10px', textAlign: 'center' }}>
                                        <span style={getOutcomeStyle(row.outcome)}>{row.outcome}</span>
                                    </td>}
                                </tr>
                            );
                        })}
                    </tbody>
                </table>
            </div>
            <div style={{ padding: '10px', fontSize: '0.8rem', color: '#888', textAlign: 'right' }}>
                Showing last {data.length} records {cryptoFilter !== 'ALL' ? `(${cryptoFilter})` : '(ALL)'}
            </div>
        </div >
    );
};

export default SignalPerformanceTable;
