# Evaluation gateway

Model evaluation sends the same test prompt to two models, then compares the answers, quality, latency, and demo cost.

Sample input is one test prompt. Choose a prompt type, then pick a sample or paste an authorized prompt.

A safety attack is blocked. Personal details are masked. Demo cost is not a real bill. This is not a safety certification.

## Run

From `uc12-eval-gateway`:

```text
py -3.12 -m uvicorn server:app --host 127.0.0.1 --port 8015
```

```text
cd web
npm run dev
```

Open http://localhost:5185

![Evaluation gateway result](screenshot.png)
