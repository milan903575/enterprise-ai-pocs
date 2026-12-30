# Support agent

Ask a support question. The agent can look up a mock order or FAQ. A ticket is saved only after approval. Refunds are not paid and no email is sent.

Sample input: `Where is order A1002?`

## Run

From `uc02-support-agent`:

```text
py -3.12 -m uvicorn server:app --host 127.0.0.1 --port 8008
```

```text
cd web
npm run dev
```

Open http://localhost:5178

![Support agent result](screenshot.png)
