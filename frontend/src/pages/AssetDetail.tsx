import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { getAssets, deleteAsset } from "../api";
import PriceChart from "../components/PriceChart";


export default function AssetDetail() {
  const { symbol } = useParams();
  const navigate = useNavigate();
  const [assets, setAssets] = useState<any[]>([]);
  const [timeframe, setTimeframe] = useState<string>(localStorage.getItem("chart_tf") || "1m");

  const handleTimeframeChange = (tf: string) => {
    setTimeframe(tf);
    localStorage.setItem("chart_tf", tf);
  };

  useEffect(() => {
    getAssets().then(res => setAssets(res.data)).catch(console.error);
  }, []);

  const handleSwitch = (newSymbol: string) => {
    navigate(`/asset/${newSymbol}`);
  };

  const handleDelete = async () => {
    if (!symbol) return;
    if (confirm(`¿Estás seguro de ELIMINAR ${symbol} y todo su historial?`)) {
      try {
        await deleteAsset(symbol);
        alert("Eliminado correctamente.");
        window.location.href = "/";
      } catch (e) {
        alert("Error eliminando asset");
        console.error(e);
      }
    }
  };

  return (
    <div style={{ height: 'calc(100vh - 60px)', display: 'flex', flexDirection: 'column' }}>
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        paddingBottom: '10px',
        marginBottom: '10px',
        borderBottom: '1px solid #eee'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '15px' }}>
          <select
            value={symbol}
            onChange={(e) => handleSwitch(e.target.value)}
            style={{
              padding: '2px 6px',
              fontSize: '0.85rem',
              fontWeight: 'bold',
              borderRadius: '4px',
              border: '1px solid #ccc',
              backgroundColor: '#fff',
              cursor: 'pointer',
              boxShadow: '0 1px 3px rgba(0,0,0,0.1)',
              height: '30px'
            }}
          >
            {[...assets].sort((a, b) => a.symbol.localeCompare(b.symbol)).map((a: any) => (
              <option key={a.id} value={a.symbol}>
                {a.symbol}
              </option>
            ))}
          </select>
        </div>

        <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
          {/* Delete Button */}
          <button
            onClick={handleDelete}
            style={{
              backgroundColor: '#ffebee',
              color: '#c62828',
              border: '1px solid #ffcdd2',
              padding: '5px 10px',
              borderRadius: '5px',
              cursor: 'pointer',
              fontWeight: 'bold',
              fontSize: '0.8rem'
            }}
          >
            Eliminar {symbol}
          </button>
        </div>
      </div>

      <div style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '20px', paddingRight: '10px' }}>
        {/* 1. Gráfico + 2. Tabla (rendered inside PriceChart) */}
        <div style={{ minHeight: '750px' }}>
          <PriceChart
            key={`${symbol}-${timeframe}`}
            symbol={symbol!}
            interval={timeframe}
            onIntervalChange={handleTimeframeChange}
          />
        </div>


      </div>
    </div>
  );
}
