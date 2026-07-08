
import React, { useEffect, useState } from 'react';

const BotConfigPanel = () => {
    const [settings, setSettings] = useState<any[]>([]);
    const [loading, setLoading] = useState(true);
    const [editingKey, setEditingKey] = useState<string | null>(null);
    const [editValue, setEditValue] = useState<string>('');
    const [savingmap, setSavingMap] = useState<Record<string, boolean>>({});

    useEffect(() => {
        fetchSettings();
    }, []);

    const fetchSettings = async () => {
        try {
            const res = await fetch('http://localhost:8000/settings/');
            const data = await res.json();
            setSettings(data);
        } catch (error) {
            console.error("Error fetching settings:", error);
        } finally {
            setLoading(false);
        }
    };

    const handleEdit = (key: string, currentValue: string) => {
        setEditingKey(key);
        setEditValue(currentValue);
    };

    const handleSave = async (key: string) => {
        setSavingMap({ ...savingmap, [key]: true });
        try {
            await fetch(`http://localhost:8000/settings/${key}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ value: editValue })
            });
            await fetchSettings();
            setEditingKey(null);
        } catch (error) {
            console.error("Error updating setting:", error);
            alert("Error saving setting.");
        } finally {
            setSavingMap({ ...savingmap, [key]: false });
        }
    };

    // Group by Category
    const groupedSettings = settings.reduce((acc: any, curr: any) => {
        const cat = curr.category || 'General';
        if (!acc[cat]) acc[cat] = [];
        acc[cat].push(curr);
        return acc;
    }, {});

    if (loading) return <div>Cargando configuración...</div>;

    return (
        <div style={{ maxWidth: '800px', margin: '0 auto', fontFamily: 'Arial, sans-serif' }}>
            <h2>⚙️ Configuración del Bot</h2>
            <p style={{ color: '#666', fontSize: '0.9rem' }}>
                Ajusta los parámetros operativos del bot en tiempo real. Los cambios se aplican automáticamente en el siguiente ciclo de escaneo (aprox. cada 5-10s).
            </p>

            {Object.entries(groupedSettings).map(([category, items]: any) => (
                <div key={category} style={{ marginBottom: '20px', border: '1px solid #ddd', borderRadius: '8px', overflow: 'hidden' }}>
                    <div style={{ padding: '10px 15px', backgroundColor: '#f5f5f5', borderBottom: '1px solid #ddd', fontWeight: 'bold' }}>
                        {category}
                    </div>
                    <div style={{ padding: '15px' }}>
                        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                            <thead>
                                <tr style={{ textAlign: 'left', fontSize: '0.85rem', color: '#888' }}>
                                    <th style={{ paddingBottom: '10px', width: '25%' }}>Parámetro</th>
                                    <th style={{ paddingBottom: '10px', width: '20%' }}>Valor Actual</th>
                                    <th style={{ paddingBottom: '10px', width: '15%' }}>Por Defecto</th>
                                    <th style={{ paddingBottom: '10px', width: '40%' }}>Descripción / Acción</th>
                                </tr>
                            </thead>
                            <tbody>
                                {items.map((s: any) => (
                                    <tr key={s.key} style={{ borderTop: '1px solid #eee' }}>
                                        <td style={{ padding: '12px 0', verticalAlign: 'top', fontWeight: '500' }}>
                                            {s.key}
                                        </td>
                                        <td style={{ padding: '12px 0', verticalAlign: 'top' }}>
                                            {editingKey === s.key ? (
                                                <input
                                                    type="text"
                                                    value={editValue}
                                                    onChange={(e) => setEditValue(e.target.value)}
                                                    style={{ padding: '4px', width: '80px', borderRadius: '4px', border: '1px solid #ccc' }}
                                                />
                                            ) : (
                                                <span style={{ fontWeight: 'bold', color: '#2962FF' }}>{s.value}</span>
                                            )}
                                        </td>
                                        <td style={{ padding: '12px 0', verticalAlign: 'top', color: '#999', fontSize: '0.9rem' }}>
                                            {s.default_value}
                                        </td>
                                        <td style={{ padding: '12px 0', verticalAlign: 'top', fontSize: '0.85rem', color: '#555' }}>
                                            <div style={{ marginBottom: '5px' }}>{s.description}</div>
                                            {editingKey === s.key ? (
                                                <div style={{ display: 'flex', gap: '5px' }}>
                                                    <button
                                                        onClick={() => handleSave(s.key)}
                                                        disabled={savingmap[s.key]}
                                                        style={{ backgroundColor: '#4CAF50', color: 'white', border: 'none', padding: '4px 10px', borderRadius: '4px', cursor: 'pointer' }}
                                                    >
                                                        {savingmap[s.key] ? '...' : 'Guardar'}
                                                    </button>
                                                    <button
                                                        onClick={() => setEditingKey(null)}
                                                        style={{ backgroundColor: '#f44336', color: 'white', border: 'none', padding: '4px 10px', borderRadius: '4px', cursor: 'pointer' }}
                                                    >
                                                        Cancelar
                                                    </button>
                                                </div>
                                            ) : (
                                                <button
                                                    onClick={() => handleEdit(s.key, s.value)}
                                                    style={{ backgroundColor: '#eee', border: '1px solid #ccc', padding: '2px 8px', borderRadius: '4px', cursor: 'pointer', fontSize: '0.8rem' }}
                                                >
                                                    ✎ Editar
                                                </button>
                                            )}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            ))}

            {/* Removing duplicated dictionary section from here as it was moved to Settings.tsx */}
        </div>
    );
};

export default BotConfigPanel;
