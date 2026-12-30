# Text to SQL

Ask a question in plain language. The app writes SQL, checks it, then runs it on the allowed tables.

Sample input: `How many sales rows are there?`

The salary table is not allowed.

## Run

From `C:\Projects\ai-projects`:

```text
py -3.12 -m fastapi dev uc04-text-to-sql/server.py --port 8002
```

```text
cd uc04-text-to-sql\web
npm run dev
```

Open http://localhost:5174

![Text to SQL result](screenshot.png)
