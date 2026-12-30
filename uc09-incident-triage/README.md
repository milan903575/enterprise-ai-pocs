# Incident triage

Pick a mock incident, paste logs, or upload a log file. The app suggests a runbook and the fix steps.

Sample input is one log line per row, as `service: message`.

A change is simulated only after approval. The app does not run shell commands.

## Run

From `uc09-incident-triage`:

```text
py -3.12 -m uvicorn server:app --host 127.0.0.1 --port 8012
```

```text
cd web
npm run dev
```

Open http://localhost:5182

![Incident triage result](screenshot.png)
