import { useEffect, useState } from "react";
import { getAssets, addAsset } from "../api";
import { Link } from "react-router-dom";

export default function AssetList() {
  const [assets, setAssets] = useState<any[]>([]);
  const [symbol, setSymbol] = useState("");

  const load = () =>
    getAssets().then((res) => setAssets(res.data));

  useEffect(load, []);

  const handleAdd = () => {
    if (!symbol) return;
    addAsset({
      symbol,
      base_asset: symbol.slice(0, -4),
      quote_asset: symbol.slice(-4),
    }).then(load);
  };

  return (
    <div>
      <h2>Activos seguidos</h2>

      <input
        placeholder="BTCUSDT"
        value={symbol}
        onChange={(e) => setSymbol(e.target.value.toUpperCase())}
      />
      <button onClick={handleAdd}>Agregar</button>

      <ul>
        {assets.map((a) => (
          <li key={a.id}>
            <Link to={`/asset/${a.symbol}`}>{a.symbol}</Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
