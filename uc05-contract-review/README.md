# Contract review

Pick a fictional contract or RFP, or upload one. The app compares each clause with the playbook.

The review is advisory only. It is not a legal conclusion.

## Run

From `uc05-contract-review`:

```text
py -3.12 -m uvicorn server:app --host 127.0.0.1 --port 8011
```

```text
cd web
npm run dev
```

Open http://localhost:5181

![Contract review result](screenshot.png)
