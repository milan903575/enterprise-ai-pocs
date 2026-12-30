# Visual inspect

Upload a parcel photo or pick a sample. The vision model lists visible defects.

A blurry, dark, unclear, or low-confidence photo is flagged for a person. The app does not reject a parcel.

Sample photos are in `photos`.

## Run

From `uc08-visual-inspect`:

```text
py -3.12 -m uvicorn server:app --host 127.0.0.1 --port 8009
```

```text
cd web
npm run dev
```

Open http://localhost:5179

![Visual inspect result](screenshot.png)
