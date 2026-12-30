# Call review

Pick a sample call or upload a finished recording. The app writes a transcript, masks personal details, and suggests a summary, disposition, and actions.

This is batch review of a finished recording. It does not listen to a live call.

Sample calls are in `calls`.

## Run

From `uc06-call-review`:

```text
py -3.12 -m uvicorn server:app --host 127.0.0.1 --port 8014
```

```text
cd web
npm run dev
```

Open http://localhost:5184

![Call review result](screenshot.png)
