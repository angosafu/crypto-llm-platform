import { useEffect, useState } from "react";
import { getSignalPerformance } from "../api";

export default function MLMonitor() {
  const [signals, setSignals] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchSignals = async () => {
    try {
      const res = await getSignalPerformance(500); // Fetch up to 500 recent performance records
      
      // Filter only those that have ML Probability attached AND were actually executed on OKX
      const mlSignals = res.data.filter((s: any) =>
        (s.ml_probability !== null && s.ml_probability !== undefined) ||
        (s.ml_probability_v2 !== null && s.ml_probability_v2 !== undefined)
      ).filter((s: any) => s.execution_type === "DAY_MODE" || s.execution_type === "SWING_MODE");
      
      setSignals(mlSignals);
    } catch (e) {
      console.error("Error fetching ML signals", e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSignals();
    const interval = setInterval(fetchSignals, 15000); // Refresh every 15s
    return () => clearInterval(interval);
  }, []);

  const formatDate = (dateStr: string) => {
    const d = new Date(dateStr);
    const pad = (n: number) => n.toString().padStart(2, "0");
    return `${pad(d.getDate())}/${pad(d.getMonth() + 1)} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  };

  return (
    <div className="bg-white p-6 rounded shadow mt-6">
      <h2 className="text-xl font-bold mb-4 flex items-center">
        🤖 Monitor IA (Modo Sombra)
      </h2>
      <p className="text-xs text-gray-500 mb-2">
        v1 (score de confluencia) no discrimina bien ganadores/perdedores (AUC ~0.50 medido
        contra datos reales) — se muestra solo de referencia. El veredicto usa v2, calibrado
        con el percentil 75 de sus propias predicciones históricas (28.6% win rate vs 13.5%
        base), no un corte fijo en 50%.
      </p>
      
      {loading ? (
        <p>Cargando predicciones...</p>
      ) : signals.length === 0 ? (
        <p className="text-gray-500">Aún no hay predicciones de IA registradas.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full bg-white border">
            <thead>
              <tr className="bg-gray-100 border-b">
                <th className="py-2 px-4 text-left">Fecha</th>
                <th className="py-2 px-4 text-left">Par</th>
                <th className="py-2 px-4 text-left">Señal (OKX)</th>
                <th className="py-2 px-4 text-center">Prob. IA v1</th>
                <th className="py-2 px-4 text-center">Prob. IA v2</th>
                <th className="py-2 px-4 text-center">Veredicto (v2)</th>
              </tr>
            </thead>
            <tbody>
              {signals.map((sig) => {
                const hasV1 = sig.ml_probability !== null && sig.ml_probability !== undefined;
                const hasV2 = sig.ml_probability_v2 !== null && sig.ml_probability_v2 !== undefined;
                const probV1 = hasV1 ? sig.ml_probability * 100 : null;
                const probV2 = hasV2 ? sig.ml_probability_v2 * 100 : null;
                // Umbral calibrado con datos reales (percentil 75 de las predicciones
                // históricas de v2, tools/ml_train_model_v2.py): 28.6% win rate vs 13.5%
                // base. Un corte fijo en 50% no tiene sentido con una tasa de acierto
                // base tan baja — casi ningún trade real la supera.
                const V2_APPROVAL_THRESHOLD = 17.0;
                const isApproved = hasV2 ? probV2! >= V2_APPROVAL_THRESHOLD : null;
                const color = isApproved === null
                  ? "text-gray-500"
                  : isApproved ? "text-green-600 font-bold" : "text-red-600 font-bold";
                const bg = isApproved === null ? "bg-gray-100" : isApproved ? "bg-green-100" : "bg-red-100";

                return (
                  <tr key={sig.id} className="border-b hover:bg-gray-50">
                    <td className="py-2 px-4">
                      {formatDate(sig.entry_time || sig.timestamp)}
                    </td>
                    <td className="py-2 px-4 font-semibold">
                      {sig.symbol || "N/A"}
                    </td>
                    <td className="py-2 px-4">
                      {sig.signal_type?.includes("LONG") ? "🟢 LONG" : "🔴 SHORT"}
                    </td>
                    <td className="py-2 px-4 text-center text-gray-500">
                      {probV1 !== null ? `${probV1.toFixed(1)}%` : "—"}
                    </td>
                    <td className="py-2 px-4 text-center">
                      {probV2 !== null ? `${probV2.toFixed(1)}%` : "—"}
                    </td>
                    <td className="py-2 px-4 text-center">
                      <span className={`px-3 py-1 rounded-full text-xs ${color} ${bg}`}>
                        {isApproved === null ? "SIN DATO v2" : isApproved ? "✅ APROBADO" : "⛔ RECHAZADO"}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      
      <div className="mt-4 text-sm text-gray-500 bg-blue-50 p-3 rounded">
        <strong>Info:</strong> Mostrando únicamente operaciones enviadas a OKX. Las señales descartadas por filtros o IA no aparecen aquí.
      </div>
    </div>
  );
}
