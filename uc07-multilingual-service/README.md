# Multilingual

Type or speak a service question and pick the answer language. The answer is the stored FAQ line in that language.

Sample input: `How long do I have to return an item?`

## Run

From `C:\Projects\ai-projects`:

```text
py -3.12 -m fastapi dev uc07-multilingual-service/server.py --port 8003
```

```text
cd uc07-multilingual-service\web
npm run dev
```

Open http://localhost:5175

![Multilingual result](screenshot.png)
