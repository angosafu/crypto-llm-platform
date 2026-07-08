# Signals Dashboard

Monitor real-time trading signals (Trend & Alpha) and verify system health.

## Setup

1.  **Create/Activate Virtual Environment** (Recommended):
    ```bash
    python3 -m venv venv
    source venv/bin/activate
    ```

2.  **Install Dependencies**:
    ```bash
    pip install -r tools/requirements_dashboard.txt
    ```
    *Note: `portalocker` is required for safe concurrent log reading/writing.*

## Running the Dashboard

The dashboard is integrated into the main platform menu as "Alpha Signals 🚀". However, it runs as a separate process.

**You must run both the main frontend and this dashboard simultaneously.**

Execute the following command from the project root:

```bash
streamlit run tools/dashboard_signals.py
```

## Features

-   **Dual Data Mode**: 
    -   **Mode A (DB)**: Reads directly from the bot's database (`bot_signals` table).
    -   **Mode B (JSONL)**: Reads from `logs/signals.jsonl` (fallback if DB unavailable).
-   **Visualizations**:
    -   Interactive Candlestick Chart (5m) with Signal Markers.
    -   Entry, Stop Loss, and Take Profit lines.
-   **Health Check**: Monitors latency of signals for Trend and Alpha strategies.
-   **Data Table**: Detailed view of signals with metadata export.

## Troubleshooting

-   **"Candles not available"**: The dashboard will function without candle data, displaying only signals and metrics. Ensure DB access or provide a `candles.csv` dump for chart visualization.
-   **Locking Errors**: If you see file locking errors, ensure no other process has exclusively locked `logs/signals.jsonl` (though readers should be non-blocking).
