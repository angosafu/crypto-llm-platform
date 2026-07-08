---
description: Setup and run the Crypto LLM Platform components
---

This workflow guides you through setting up the environment, databases, and starting the services.

1. **Verify Database Directory**: Ensure the data directory for Postgres exists.
   ```bash
   mkdir -p db_data
   ```

2. **Build and Start Services**: Use Docker Compose to build and start the entire stack.
   // turbo
   ```bash
   docker-compose up --build -d
   ```

3. **Verify Containers**: Check if all containers are running successfully.
   // turbo
   ```bash
   docker-compose ps
   ```

4. **Initialize Database** (Auto-handled):
   The backend service automatically creates tables on startup via `Base.metadata.create_all(bind=engine)` in `main.py`.

5. **Load example assets**:
   You can manually add assets using the API once it's up.
   ```bash
   curl -X POST "http://localhost:8000/assets" \
     -H "Content-Type: application/json" \
     -d '{"symbol": "BTCUSDT"}'
     
   curl -X POST "http://localhost:8000/assets" \
     -H "Content-Type: application/json" \
     -d '{"symbol": "ETHUSDT"}'
   ```

6. **Check Backend Status**:
   // turbo
   ```bash
   curl http://localhost:8000/health
   ```

7. **Access Frontend**:
   Open your browser at [http://localhost:3000](http://localhost:3000).

8. **Stop Services**:
   When done, stop the services.
   ```bash
   docker-compose down
   ```
