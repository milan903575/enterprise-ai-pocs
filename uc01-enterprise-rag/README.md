# Enterprise RAG

Ask a policy question. The app answers from the saved PDFs and shows the source.

Sample input: `What is the leave policy?`

The answer is limited to the saved documents. A manager question can use manager documents. An employee question cannot.

## Run

From `C:\Projects\ai-projects`:

```text
py -3.12 -m fastapi dev uc01-enterprise-rag/server.py --port 8001
```

```text
cd uc01-enterprise-rag\web
npm run dev
```

Open http://localhost:5173

![Enterprise RAG result](screenshot.png)
