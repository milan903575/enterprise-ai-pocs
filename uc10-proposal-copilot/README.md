# Proposal copilot

Pick a fictional RFP or upload one. The draft uses approved capability sheets. Prices come from the rate card.

The draft is not a binding quote.

## Run

From `uc10-proposal-copilot`:

```text
py -3.12 -m uvicorn server:app --host 127.0.0.1 --port 8010
```

```text
cd web
npm run dev
```

Open http://localhost:5180

![Proposal copilot result](screenshot.png)
