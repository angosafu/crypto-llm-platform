import AssetList from "../components/AssetList";
import MLMonitor from "../components/MLMonitor";

export default function Dashboard() {
  return (
    <div>
      <h1>📊 Crypto Dashboard</h1>
      <AssetList />
      <MLMonitor />
    </div>
  );
}
