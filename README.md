# Enterprise AI POCs

Local proof-of-concept apps for enterprise AI use cases. Each app has its own folder, API, and page. The sample data is fictional. A person still reviews the result.

These apps run on this machine. They are not a live ERP, a production support desk, or a safety certification.

## Apps

| Folder | App | Page | What the result shows |
| --- | --- | --- | --- |
| `uc01-enterprise-rag` | Enterprise RAG | http://localhost:5173 | A policy answer with the source PDF |
| `uc02-support-agent` | Support agent | http://localhost:5178 | An order lookup and a suggested reply |
| `uc03-document-extract` | Document extract | http://localhost:5177 | Invoice or purchase-order JSON |
| `uc04-text-to-sql` | Text to SQL | http://localhost:5174 | Checked SQL and the query result |
| `uc05-contract-review` | Contract review | http://localhost:5181 | Clause table against the playbook |
| `uc06-call-review` | Call review | http://localhost:5184 | Transcript, summary, and disposition |
| `uc07-multilingual-service` | Multilingual | http://localhost:5175 | FAQ answer in the chosen language |
| `uc08-visual-inspect` | Visual inspect | http://localhost:5179 | Parcel condition and visible defects |
| `uc09-incident-triage` | Incident triage | http://localhost:5182 | Runbook, fix steps, and approval |
| `uc10-proposal-copilot` | Proposal copilot | http://localhost:5180 | Draft proposal and rate-card price |
| `uc11-supply-chain` | Supply chain | http://localhost:5183 | Reorder or transfer recommendation |
| `uc12-eval-gateway` | Evaluation gateway | http://localhost:5185 | Two model answers compared |

## Setup

1. Install Python 3.12 and Node.js.
2. Copy `.env.example` to `.env`.
3. Put your own `GROQ_API_KEY` in `.env`. Add `LANGSMITH_API_KEY` if you want traces.
4. From this folder:

```text
py -3.12 -m pip install -r requirements.txt
```

5. In each app `web` folder, run `npm install` once.

## Run one app

Start the API first, then the page. Example for document extract:

```text
cd uc03-document-extract
py -3.12 -m uvicorn server:app --host 127.0.0.1 --port 8007
```

```text
cd uc03-document-extract\web
npm run dev
```

Open http://localhost:5177

The other apps use the same pattern. Ports and start commands are in `rundoc.txt` and in each app README.

## Screenshots

Each screenshot shows the page after a sample run, with the result visible.

### Enterprise RAG

![Enterprise RAG result](screenshots/uc01-enterprise-rag.png)

### Support agent

![Support agent result](screenshots/uc02-support-agent.png)

### Document extract

![Document extract result](screenshots/uc03-document-extract.png)

### Text to SQL

![Text to SQL result](screenshots/uc04-text-to-sql.png)

### Contract review

![Contract review result](screenshots/uc05-contract-review.png)

### Call review

![Call review result](screenshots/uc06-call-review.png)

### Multilingual

![Multilingual result](screenshots/uc07-multilingual-service.png)

### Visual inspect

![Visual inspect result](screenshots/uc08-visual-inspect.png)

### Incident triage

![Incident triage result](screenshots/uc09-incident-triage.png)

### Proposal copilot

![Proposal copilot result](screenshots/uc10-proposal-copilot.png)

### Supply chain

![Supply chain result](screenshots/uc11-supply-chain.png)

### Evaluation gateway

![Evaluation gateway result](screenshots/uc12-eval-gateway.png)
