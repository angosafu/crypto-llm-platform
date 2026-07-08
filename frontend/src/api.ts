import axios from "axios";

export const API = axios.create({
  baseURL: "http://localhost:8000", // cambia si usas docker
});

// Assets
export const getAssets = () => API.get("/assets");
export const addAsset = (data: any) => API.post("/assets", data);
export const deleteAsset = (symbol: string) => API.delete(`/assets/${symbol}`);

// Prices
export const getPrices = (symbol: string, limit = 100, interval = "1m") =>
  API.get(`/prices?symbol=${symbol}&limit=${limit}&interval=${interval}`);

export const getTicker = () => API.get("/prices/ticker");

// Signals
// Market Structure
export const getStructure = (symbol: string) => API.get(`/signals/structure/${symbol}`);

export const getSignals = (symbol?: string) => API.get('/signals', { params: { symbol } });

export const getSignalHistory = (symbol?: string, limit = 100, only_actionable = false) => {
  let url = `/signals/history?limit=${limit}&only_actionable=${only_actionable}`;
  if (symbol) url += `&symbol=${symbol}`;
  return API.get(url);
};

export const getSignalPerformance = (limit = 100) => {
  return API.get(`/signals/performance?limit=${limit}`);
};

// LLM
export const llmChat = (message: string, symbols: string[]) =>
  API.post("/llm/chat", { message, symbols });

// Bot & Execution
export const toggleAssetBot = (symbol: string, active: boolean) =>
  API.post(active ? "/assets/activate" : "/assets/deactivate", { symbol });



export const executeTrade = (data: {
  symbol: string;
  signal: string;
  leverage?: number;
  percentage?: number;
  sl_price?: number;
  tp_price?: number;
  entry_price?: number;
  order_type?: string;
}) => API.post("/signals/execute", data);


export const getSignalScores = (signalId: number) => API.get(`/signals/${signalId}/scores`);

// Settings
export const getSettings = () => API.get('/settings/');
export const updateDayMode = (enabled: boolean) => API.post('/settings/day-mode', { enabled });
export const updateMorningShield = (enabled: boolean) => API.post('/settings/morning-shield', { enabled });
export const updateMlActiveMode = (enabled: boolean) => API.post('/settings/ml-active-mode', { enabled });
export const getImportantSettings = () => API.get('/settings/important');
export const saveImportantSettings = (payload: any) => API.post('/settings/important', payload);
export const applyImportantSettings = (payload: any, restart = true) =>
  API.post(`/settings/important/apply?restart=${restart ? "true" : "false"}`, payload);

// Metrics
export const fetchOkxHistory = (limit = 100) => API.get(`/metrics/okx-history?limit=${limit}`);
