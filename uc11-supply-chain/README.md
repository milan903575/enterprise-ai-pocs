# Supply chain exceptions

Pick a sample exception or paste an order. The supervisor asks the inventory, shipment, and supplier agents, then recommends a fix.

Sample input uses `order_id`, `sku`, `warehouse`, `needed`, and `kind`. Kind is `stockout` or `late_shipment`.

A reorder or transfer is simulated only after approval. The app does not buy stock or dispatch a shipment.

## Run

From `uc11-supply-chain`:

```text
py -3.12 -m uvicorn server:app --host 127.0.0.1 --port 8013
```

```text
cd web
npm run dev
```

Open http://localhost:5183

![Supply chain result](screenshot.png)
