import SignalPerformanceTable from "../components/SignalPerformanceTable";

export default function Performance() {
    return (
        <div className="container mx-auto p-4">
            <h1 className="text-2xl font-bold mb-6 text-white">📈 Performance Analytics</h1>
            <SignalPerformanceTable />
        </div>
    );
}
