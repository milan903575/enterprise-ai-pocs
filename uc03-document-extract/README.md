# Document extract

Upload an invoice, tax invoice, or purchase order. The pages go to the vision model. The app returns JSON, can save it, and can export it.

Sample files are in `samples`.

A matching invoice number or purchase order number is flagged as a duplicate. Another document type stops.

## Run

From `uc03-document-extract`:

```text
py -3.12 -m uvicorn server:app --host 127.0.0.1 --port 8007
```

```text
cd web
npm run dev
```

Open http://localhost:5177

![Document extract result](screenshot.png)
