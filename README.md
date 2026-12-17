# Clear Air Window
Winter Hacks 2026 (WeMakeDevs x AWS Builder Center). Helps a campus cricket captain pick **when and where to practise** during winter smog, and shows **how much to trust** each reading.

## Architecture
`EventBridge (30 min)` -> `Lambda (ingest)` -> `DynamoDB` <- `Lambda (api)` <- `API Gateway (HTTP API)` <- `Amplify (frontend/index.html)`

- **Scoring (`backend/common/scoring.py`):** Inverse-distance (`D0 = 3 km`) and staleness (`tau = 3 h`) exponential weighting across nearby OpenAQ v3 PM2.5 stations, CPCB-aligned categories, practice guidance, station spread, and confidence level (`high` / `medium` / `low`).
- **API Endpoints:** `GET /grounds`, `GET /compare` (ranks all grounds and picks the best ground right now), and `GET /recommend?ground=<id>`.

## Run Locally
1. (Optional) Copy `.env.example` to `.env` and add your OpenAQ v3 key (`OPENAQ_API_KEY=...`) for live station data. Without a key, the local server runs in demo mode with realistic sample readings.
2. Start the local server:
   ```bash
   python -u local_server.py
   ```
3. Open `http://localhost:8000` in your browser.

## Deploy on AWS (SAM + Amplify)
```bash
sam build
sam deploy --guided   # stack name: clear-air-window, pass OpenAqApiKey
```
Paste the `ApiUrl` output into `RAW_API_URL` in `frontend/index.html` and deploy `frontend/` to AWS Amplify Hosting (or test locally with `sam local start-api`).

## Test Scoring
```bash
python tests/test_scoring.py
```

## Hackathon Submission Notes (Winter Hacks 2026)
- **Demo video (< 3 min):** Show AWS in action (`sam build` / `sam deploy` or `sam local`, DynamoDB/Lambda/API Gateway, and the live UI comparing grounds).
- **AI Tool Disclosure:** List any AI coding assistants used in your submission writeup.
