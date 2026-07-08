
import React, { useEffect, useState } from 'react';

interface WorkerStatus {
    status: 'running' | 'stalled' | 'stopped';
    last_heartbeat: string | null;
    age_seconds?: number;
    details: any;
}

interface SystemStatusData {
    workers: Record<string, WorkerStatus>;
    llm_service: 'running' | 'error' | 'stopped' | 'unknown';
    backend: 'running';
    timestamp: string;
}

const SystemStatusPanel: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
    const [status, setStatus] = useState<SystemStatusData | null>(null);
    const [loading, setLoading] = useState(true);

    const fetchStatus = async () => {
        try {
            const res = await fetch('http://localhost:8000/system/status');
            const data = await res.json();
            setStatus(data);
        } catch (e) {
            console.error("Failed to fetch system status", e);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        fetchStatus();
        const interval = setInterval(fetchStatus, 5000); // 5s poll
        return () => clearInterval(interval);
    }, []);

    if (!status) return compact ? <div style={{ fontSize: '0.8rem' }}>Loading...</div> : <div>Loading System Status...</div>;

    // Helper for badges
    const renderBadge = (label: string, state: string, age?: number) => {
        let color = '#ccc';
        let text = state.toUpperCase();

        if (state === 'running') color = '#4caf50'; // Green
        else if (state === 'stalled') color = '#ff9800'; // Orange
        else if (state === 'stopped' || state === 'error') color = '#f44336'; // Red

        if (compact) {
            // Compact Badge (Just dot and text)
            return (
                <div style={{ display: 'flex', alignItems: 'center', gap: '5px', fontSize: '0.8rem' }} title={`${label}: ${text} ${age ? `(${age}s ago)` : ''}`}>
                    <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: color }}></div>
                    <span style={{ fontWeight: 'bold', color: '#555' }}>{label}</span>
                </div>
            );
        }

        // Full Badge
        return (
            <div style={{
                display: 'flex', alignItems: 'center', gap: '8px',
                background: '#fff', padding: '8px 12px', borderRadius: '8px',
                border: `1px solid ${color}`, minWidth: '140px'
            }}>
                <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: color }}></div>
                <div style={{ display: 'flex', flexDirection: 'column' }}>
                    <span style={{ fontWeight: 'bold', fontSize: '0.8rem', color: '#333' }}>{label}</span>
                    <span style={{ fontSize: '0.7rem', color }}>{text} {age !== undefined ? `(${age}s ago)` : ''}</span>
                </div>
            </div>
        );
    };

    return (
        <div style={compact ? {
            display: 'flex', gap: '15px', alignItems: 'center',
            padding: '5px 10px', background: 'transparent',
        } : {
            display: 'flex', gap: '16px', flexWrap: 'wrap',
            padding: '16px', background: '#f5f5f5', borderRadius: '8px', marginBottom: '20px',
            boxShadow: '0 2px 4px rgba(0,0,0,0.05)'
        }}>
            {!compact && <div style={{ display: 'flex', alignItems: 'center', marginRight: 'auto' }}>
                <h3 style={{ margin: 0, fontSize: '1rem', color: '#555' }}>🔌 System Monitor</h3>
            </div>}

            {renderBadge("Backend", status.backend)}
            {renderBadge("LLM", status.llm_service)}

            {Object.entries(status.workers).map(([name, info]) => (
                <React.Fragment key={name}>
                    {renderBadge(name === 'worker_bot' ? 'Bot' : (name === 'worker_ingest' ? 'Ingest' : name), info.status, info.age_seconds)}
                </React.Fragment>
            ))}
        </div>
    );
};

export default SystemStatusPanel;
