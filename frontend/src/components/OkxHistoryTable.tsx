import React, { useEffect, useState } from "react";
import { fetchOkxHistory } from "../api";

export const OkxHistoryTable: React.FC = () => {
    const [history, setHistory] = useState<any[]>([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    const [symbolFilter, setSymbolFilter] = useState<string>("");
    const [outcomeFilter, setOutcomeFilter] = useState<string>("ALL");
    const [directionFilter, setDirectionFilter] = useState<string>("ALL");
    const [dateFilter, setDateFilter] = useState<string>("ALL");
    const [kindFilter, setKindFilter] = useState<string>("ALL");

    useEffect(() => {
        const loadData = async () => {
            try {
                setLoading(true);
                const res = await fetchOkxHistory(200);
                setHistory(res.data);
                setError(null);
            } catch (err: any) {
                console.error("Failed to load OKX History", err);
                setError(err.message || "Error loading OKX history");
            } finally {
                setLoading(false);
            }
        };
        loadData();
        // Refresh every 30 seconds
        const interval = setInterval(loadData, 30000);
        return () => clearInterval(interval);
    }, []);

    const formatTime = (msStr: string | null) => {
        if (!msStr) return "-";
        const ms = parseInt(msStr);
        if (isNaN(ms)) return msStr;
        const dObj = new Date(ms);
        return `${dObj.getUTCDate().toString().padStart(2, '0')}/${(dObj.getUTCMonth() + 1).toString().padStart(2, '0')}/${dObj.getUTCFullYear()} ${dObj.getUTCHours().toString().padStart(2, '0')}:${dObj.getUTCMinutes().toString().padStart(2, '0')} UTC`;
    };

    const formatMoney = (val: number | null) => {
        if (val === null || val === undefined) return "-";
        return val.toLocaleString("en-US", { style: "currency", currency: "USD" });
    };

    const filteredHistory = history.filter(row => {
        const matchSymbol = row.inst_id?.toLowerCase().includes(symbolFilter.toLowerCase());
        const outcomeVal = row.outcome || "PENDING";
        const matchOutcome = outcomeFilter === "ALL" || outcomeVal === outcomeFilter;

        const rowDirection = `${row.side}${row.pos_side ? ` (${row.pos_side})` : ""}`;
        const matchDirection = directionFilter === "ALL" || rowDirection === directionFilter;

        let matchDate = true;
        if (dateFilter !== "ALL") {
            const ms = parseInt(row.u_time);
            if (!isNaN(ms)) {
                const dObj = new Date(ms);
                const dateStr = `${dObj.getUTCFullYear()}-${(dObj.getUTCMonth() + 1).toString().padStart(2, '0')}-${dObj.getUTCDate().toString().padStart(2, '0')}`;
                matchDate = dateStr === dateFilter;
            } else {
                matchDate = false;
            }
        }

        const matchKind = kindFilter === "ALL" || (kindFilter === "CIERRE" && row.is_close_order) || (kindFilter === "ENTRADA" && !row.is_close_order);

        return matchSymbol && matchOutcome && matchDirection && matchDate && matchKind;
    });

    const availableCryptos = Array.from(
        new Set(
            history
                .map((row) => row.inst_id)
                .filter((sym) => !!sym)
        )
    ).sort();

    const availableOutcomes = Array.from(
        new Set(
            history.map((row) => row.outcome || "PENDING")
        )
    ).sort();

    const availableDirections = Array.from(
        new Set(
            history.map((row) => `${row.side}${row.pos_side ? ` (${row.pos_side})` : ""}`)
        )
    ).sort();

    const availableDates = Array.from(
        new Set(
            history.map((row) => {
                const ms = parseInt(row.u_time);
                if (isNaN(ms)) return null;
                const dObj = new Date(ms);
                return `${dObj.getUTCFullYear()}-${(dObj.getUTCMonth() + 1).toString().padStart(2, '0')}-${dObj.getUTCDate().toString().padStart(2, '0')}`;
            }).filter((d) => d !== null)
        )
    ).sort((a, b) => ((a as string) > (b as string) ? -1 : 1)); // Descending

    if (loading && history.length === 0) {
        return <div style={{ padding: '20px', textAlign: 'center', color: '#888' }}>Cargando historial de OKX...</div>;
    }

    if (error) {
        return <div style={{ padding: '20px', color: '#c62828', backgroundColor: '#ffebee', borderRadius: '8px', border: '1px solid #ffcdd2' }}>❌ Error: {error}</div>;
    }

    return (
        <div style={{ padding: '20px', backgroundColor: 'white', borderRadius: '8px', boxShadow: '0 1px 3px rgba(0,0,0,0.1)', position: 'relative' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '15px' }}>
                <div>
                    <h2 style={{ margin: 0, fontSize: '1.25rem', color: '#333' }}>📊 OKX Execution History</h2>
                    <p style={{ margin: '5px 0 0 0', fontSize: '0.85rem', color: '#666' }}>
                        Sincronización histórica del exchange incluyendo PnL y tarifas reales.
                    </p>
                </div>
                <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
                    <select
                        value={dateFilter}
                        onChange={(e) => setDateFilter(e.target.value)}
                        style={{
                            border: '1px solid #ddd',
                            padding: '6px 10px',
                            borderRadius: '4px',
                            backgroundColor: '#fff',
                            fontSize: '0.85rem',
                            cursor: 'pointer',
                        }}
                        title="Filtrar por fecha"
                    >
                        <option value="ALL">Fecha: Todas</option>
                        {availableDates.map((d) => (
                            <option key={d as string} value={d as string}>
                                {d as string}
                            </option>
                        ))}
                    </select>
                    <select
                        value={kindFilter}
                        onChange={(e) => setKindFilter(e.target.value)}
                        style={{
                            border: '1px solid #ddd',
                            padding: '6px 10px',
                            borderRadius: '4px',
                            backgroundColor: '#fff',
                            fontSize: '0.85rem',
                            cursor: 'pointer',
                        }}
                        title="Filtrar por tipo de orden"
                    >
                        <option value="ALL">Tipo: Todos</option>
                        <option value="ENTRADA">Tipo: Entrada</option>
                        <option value="CIERRE">Tipo: Cierre</option>
                    </select>
                    <select
                        value={directionFilter}
                        onChange={(e) => setDirectionFilter(e.target.value)}
                        style={{
                            border: '1px solid #ddd',
                            padding: '6px 10px',
                            borderRadius: '4px',
                            backgroundColor: '#fff',
                            fontSize: '0.85rem',
                            cursor: 'pointer',
                        }}
                        title="Filtrar por dirección"
                    >
                        <option value="ALL">Dirección: Todas</option>
                        {availableDirections.map((dir) => (
                            <option key={dir as string} value={dir as string}>
                                {dir as string}
                            </option>
                        ))}
                    </select>
                    <select
                        value={outcomeFilter}
                        onChange={(e) => setOutcomeFilter(e.target.value)}
                        style={{
                            border: '1px solid #ddd',
                            padding: '6px 10px',
                            borderRadius: '4px',
                            backgroundColor: '#fff',
                            fontSize: '0.85rem',
                            cursor: 'pointer',
                        }}
                        title="Filtrar por resultado"
                    >
                        <option value="ALL">Resultado: Todos</option>
                        {availableOutcomes.map((out) => (
                            <option key={out as string} value={out as string}>
                                {out as string}
                            </option>
                        ))}
                    </select>
                    <select
                        value={symbolFilter}
                        onChange={(e) => setSymbolFilter(e.target.value === "ALL" ? "" : e.target.value)}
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
                        <option value="ALL">Crypto: Todas</option>
                        {availableCryptos.map((sym) => (
                            <option key={sym as string} value={sym as string}>
                                {sym as string}
                            </option>
                        ))}
                    </select>
                    <button
                        onClick={() => { setSymbolFilter(''); setOutcomeFilter('ALL'); setDirectionFilter('ALL'); setDateFilter('ALL'); setKindFilter('ALL'); }}
                        style={{ background: '#f5f5f5', border: '1px solid #ddd', padding: '6px 12px', borderRadius: '4px', cursor: 'pointer', fontSize: '0.85rem' }}
                    >
                        🔄 Refresh
                    </button>
                </div>
            </div>

            {history.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '40px', backgroundColor: '#f9f9f9', borderRadius: '8px', border: '2px dashed #ddd' }}>
                    <p style={{ color: '#666' }}>No hay registros almacenados. Procesando sincronización pendiente...</p>
                </div>
            ) : filteredHistory.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '40px', backgroundColor: '#f9f9f9', borderRadius: '8px', border: '2px dashed #ddd' }}>
                    <p style={{ color: '#666' }}>No se encontraron operaciones con los filtros aplicados.</p>
                    <button onClick={() => { setSymbolFilter(""); setOutcomeFilter("ALL"); setDirectionFilter("ALL"); setDateFilter("ALL"); setKindFilter("ALL"); }} style={{ color: '#2962FF', background: 'none', border: 'none', cursor: 'pointer', textDecoration: 'underline' }}>Ver todos los registros</button>
                </div>
            ) : (
                <div style={{ overflowX: 'auto' }}>
                    <table style={{ minWidth: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
                        <thead>
                            <tr style={{ textAlign: 'left', borderBottom: '2px solid #eee', color: '#666', backgroundColor: '#f9f9f9', whiteSpace: 'nowrap' }}>
                                <th style={{ padding: '10px' }}>Fecha/Hora</th>
                                <th style={{ padding: '10px' }}>Activo</th>
                                <th style={{ padding: '10px' }}>ClOrdId</th>
                                <th style={{ padding: '10px' }}>Signal ID</th>
                                <th style={{ padding: '10px' }}>Cálculo</th>
                                <th style={{ padding: '10px' }}>Origen</th>
                                <th style={{ padding: '10px' }}>Resultado</th>
                                <th style={{ padding: '10px' }}>Dirección</th>
                                <th style={{ padding: '10px' }}>Estado</th>
                                <th style={{ padding: '10px', textAlign: 'right' }}>Inversión $</th>
                                <th style={{ padding: '10px', textAlign: 'right' }}>TP Est. $</th>
                                <th style={{ padding: '10px', textAlign: 'right' }}>PnL Real $</th>
                                <th style={{ padding: '10px', textAlign: 'right' }}>Tarifas</th>
                            </tr>
                        </thead>
                        <tbody>
                            {filteredHistory.map((row, idx) => {
                                const actualPnl = row.pnl_order || row.fill_pnl_sum || 0;
                                const isPositivePnL = actualPnl > 0;
                                const isNegativePnL = actualPnl < 0;
                                const pnlColor = isPositivePnL ? '#2e7d32' : isNegativePnL ? '#c62828' : '#666';

                                const outcomeBadge = () => {
                                    if (!row.outcome) return <span style={{ color: '#999' }}>-</span>;
                                    if (row.outcome === "TP_HIT") {
                                        return <span style={{ backgroundColor: '#e8f5e9', color: '#2e7d32', padding: '2px 6px', borderRadius: '4px', border: '1px solid #c8e6c9', fontSize: '0.75rem', fontWeight: 'bold' }}>TP_HIT</span>;
                                    }
                                    if (row.outcome === "SL_HIT") {
                                        return <span style={{ backgroundColor: '#ffebee', color: '#c62828', padding: '2px 6px', borderRadius: '4px', border: '1px solid #ffcdd2', fontSize: '0.75rem', fontWeight: 'bold' }}>SL_HIT</span>;
                                    }
                                    return <span style={{ backgroundColor: '#f5f5f5', color: '#666', padding: '2px 6px', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 'bold' }}>{row.outcome}</span>;
                                };

                                const calcCell = () => {
                                    let origin = "";
                                    let rsi = null, phase = "", score = null;
                                    let tier = "", riskGroup = "", btcBias = "";

                                    if (row.reason_text) {
                                        try {
                                            const parsed = JSON.parse(row.reason_text);
                                            origin = parsed.origin || "STANDARD";
                                            rsi = parsed.rsi;
                                            phase = parsed.market_phase;
                                            score = parsed.score_total;
                                            tier = parsed.tier || "";
                                            riskGroup = parsed.risk_group || "";
                                            btcBias = parsed.btc_bias || "";
                                        } catch {
                                            origin = "N/A";
                                        }
                                    }

                                    if (!origin && !row.confidence) return <span style={{ color: '#999' }}>-</span>;

                                    const showConf = row.confidence != null;
                                    const confStr = showConf ? `${(row.confidence * 100).toFixed(1)}%` : "";

                                    const renderTag = (label: string, value: string, icon: string = "") => {
                                        if (!value) return null;
                                        return (
                                            <span style={{
                                                backgroundColor: '#f8fafc', color: '#64748b',
                                                padding: '1px 5px', borderRadius: '4px', fontSize: '0.60rem', border: '1px solid #e2e8f0', whiteSpace: 'nowrap'
                                            }} title={label}>
                                                {label}: <strong style={{ color: '#334155' }}>{icon} {value.replace('GROUP_', '')}</strong>
                                            </span>
                                        );
                                    };

                                    return (
                                        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                                                {origin && (
                                                    <span
                                                        style={{
                                                            backgroundColor: origin.includes('ALPHA') ? '#f3e5f5' : '#f5f5f5',
                                                            color: origin.includes('ALPHA') ? '#7b1fa2' : '#666',
                                                            padding: '2px 6px', borderRadius: '4px', fontSize: '0.70rem', fontWeight: 'bold', display: 'inline-block'
                                                        }}
                                                        title={row.reason_text}
                                                    >
                                                        {origin}
                                                    </span>
                                                )}
                                                {confStr && <span style={{ fontSize: '0.75rem', fontWeight: 'bold', color: '#2962FF' }}>{confStr}</span>}
                                            </div>

                                            {(rsi != null || phase || score != null) && (
                                                <div style={{ fontSize: '0.65rem', color: '#666', display: 'flex', gap: '6px', marginTop: '1px', lineHeight: '1.2', flexWrap: 'wrap' }}>
                                                    {phase && <span>Fase: <strong style={{ color: '#444' }}>{phase}</strong></span>}
                                                    {rsi != null && <span>RSI: <strong style={{ color: '#444' }}>{rsi}</strong></span>}
                                                    {score != null && <span>Score: <strong style={{ color: '#444' }}>{score}</strong></span>}
                                                </div>
                                            )}

                                            {(tier || riskGroup || btcBias) && (
                                                <div style={{ display: 'flex', gap: '4px', marginTop: '2px', flexWrap: 'wrap' }}>
                                                    {renderTag("Tier", tier, tier === "GOLD" ? "🥇" : tier === "SILVER" ? "🥈" : "🥉")}
                                                    {renderTag("Risk", riskGroup)}
                                                    {renderTag("BTC", btcBias, btcBias === "BULLISH" ? "🐂" : btcBias === "BEARISH" ? "🐻" : "➖")}
                                                </div>
                                            )}
                                        </div>
                                    );
                                };

                                const originCell = () => {
                                    let modeTag = "SWING_MODE";
                                    let entryMode = "";
                                    let isDayMode = false;

                                    if (row.reason_text) {
                                        try {
                                            const parsed = JSON.parse(row.reason_text);
                                            if (parsed.execution_type === "DAY_MODE" || parsed.execution_type === "DAY_MODE_BLOCKED" || typeof parsed.block_policy_version === "string") {
                                                isDayMode = true;
                                                modeTag = "DAY_MODE";
                                            }
                                            entryMode = parsed.entry_mode || parsed.reason_code || parsed.block_reason || "";
                                        } catch {
                                            // ignore
                                        }
                                    }

                                    return (
                                        <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                                            <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                                                <span style={{ fontSize: '0.70rem', fontWeight: 'bold', color: isDayMode ? '#e65100' : '#1565c0' }}>
                                                    {modeTag}
                                                </span>
                                                {row.is_close_order ? (
                                                    <span style={{ fontSize: '0.60rem', backgroundColor: '#e0f7fa', color: '#006064', padding: '1px 4px', borderRadius: '3px', fontWeight: 'bold' }}>CIERRE</span>
                                                ) : (
                                                    <span style={{ fontSize: '0.60rem', backgroundColor: '#f3e5f5', color: '#7b1fa2', padding: '1px 4px', borderRadius: '3px', fontWeight: 'bold' }}>ENTRADA</span>
                                                )}
                                            </div>
                                            {entryMode && (
                                                <span style={{ fontSize: '0.65rem', color: '#666', fontStyle: 'italic', maxWidth: '140px', whiteSpace: 'normal', lineHeight: '1.2' }} title={entryMode}>
                                                    {entryMode}
                                                </span>
                                            )}
                                        </div>
                                    );
                                };

                                return (
                                    <tr key={row.ord_id || idx} style={{ borderBottom: '1px solid #f0f0f0', transition: 'background-color 0.2s', whiteSpace: 'nowrap' }}>
                                        <td style={{ padding: '8px 10px', color: '#333' }}>{formatTime(row.u_time)}</td>
                                        <td style={{ padding: '8px 10px', fontWeight: 'bold', color: '#333' }}>{row.inst_id}</td>
                                        <td style={{ padding: '8px 10px', fontFamily: 'monospace', color: '#888', maxWidth: '120px', overflow: 'hidden', textOverflow: 'ellipsis' }} title={row.cl_ord_id || row.ord_id}>
                                            {row.cl_ord_id || row.ord_id}
                                        </td>
                                        <td style={{ padding: '8px 10px', fontWeight: 'bold', color: '#1565c0' }}>
                                            {row.signal_id ? `#${row.signal_id}` : <span style={{ color: '#ccc' }}>-</span>}
                                        </td>
                                        <td style={{ padding: '8px 10px' }}>{calcCell()}</td>
                                        <td style={{ padding: '8px 10px' }}>{originCell()}</td>
                                        <td style={{ padding: '8px 10px' }}>{outcomeBadge()}</td>
                                        <td style={{ padding: '8px 10px' }}>
                                            <span style={{
                                                backgroundColor: row.side === "buy" ? '#e8f5e9' : '#ffebee',
                                                color: row.side === "buy" ? '#2e7d32' : '#c62828',
                                                padding: '2px 6px', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 'bold', textTransform: 'uppercase'
                                            }}>
                                                {row.side} {row.pos_side ? `(${row.pos_side})` : ""}
                                            </span>
                                        </td>
                                        <td style={{ padding: '8px 10px' }}>
                                            <span style={{
                                                backgroundColor: row.state === "filled" ? '#e3f2fd' : row.state === "canceled" ? '#f5f5f5' : '#fff3e0',
                                                color: row.state === "filled" ? '#1565c0' : row.state === "canceled" ? '#666' : '#e65100',
                                                padding: '2px 6px', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 'bold', textTransform: 'uppercase'
                                            }}>
                                                {row.state}
                                            </span>
                                        </td>
                                        <td style={{ padding: '8px 10px', textAlign: 'right', fontFamily: 'monospace', color: '#555' }}>
                                            {row.margin_est != null ? formatMoney(row.margin_est) : <span style={{ color: '#ccc' }}>—</span>}
                                        </td>
                                        <td style={{ padding: '8px 10px', textAlign: 'right', fontWeight: 'bold' }}>
                                            {row.tp_profit_est != null ? (
                                                <span style={{ color: '#2e7d32' }} title="Ganancia estimada si llega al TP1">
                                                    +{formatMoney(row.tp_profit_est)}
                                                </span>
                                            ) : <span style={{ color: '#ccc' }}>—</span>}
                                        </td>
                                        <td style={{ padding: '8px 10px', textAlign: 'right', fontWeight: 'bold' }}>
                                            {row.is_close_order && row.pnl_order != null ? (
                                                <span style={{ color: row.pnl_order >= 0 ? '#2e7d32' : '#c62828' }}>
                                                    {formatMoney(row.pnl_order)}
                                                </span>
                                            ) : <span style={{ color: '#ccc' }}>—</span>}
                                        </td>
                                        <td style={{ padding: '8px 10px', textAlign: 'right', color: '#ef5350', fontSize: '0.75rem', fontWeight: 'bold' }}>
                                            {row.fee_order ? formatMoney(Math.abs(row.fee_order)) : "-"}
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </table>
                </div>
            )}
            <div style={{ padding: '10px', fontSize: '0.8rem', color: '#888', textAlign: 'right' }}>
                Showing {filteredHistory.length} records
            </div>
        </div>
    );
};
