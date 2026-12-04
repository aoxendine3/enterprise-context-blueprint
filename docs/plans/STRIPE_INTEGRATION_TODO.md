# Stripe Integration TODO

The backend already contains a Stripe Checkout Session creation call at `labs/workspaces/Customer-Churn-Prediction/backend/app.py`. All **fixed_by_ui** parameters have been set according to the UI intents.

## Remaining **sample_only** placeholders you need to replace

| Parameter | Current placeholder | Action needed |
|-----------|--------------------|---------------|
| `mode` | `mode` variable (from request) | Set to either `"payment"` for one‑time payments or `"subscription"` for recurring billing, based on your product model. |
| `success_url` | `success_url` variable (from request) | Replace with the absolute URL of the page shown after a successful checkout (e.g., `https://yourdomain.com/success`). |
| `cancel_url` | `cancel_url` variable (from request) | Replace with the URL to which the customer is redirected if they cancel the checkout (e.g., `https://yourdomain.com/cancel`). |
| `line_items` | `[{"price": "price_...", "quantity": 1}]` | Replace `"price_..."` with actual Stripe Price IDs from your Dashboard (you may provide multiple items). |

## UI mode versioning note
The `ui_mode` parameter is set to `"hosted_page"`. This value is correct for Stripe SDK **v21.0.0 and above**. If your project uses an older Stripe SDK (< 21.0.0), change the value to `"hosted"`.

## Environment variables
Ensure the following environment variables are defined (e.g., in a `.env` file):

- `STRIPE_SECRET_KEY` – server‑side secret key (no `VITE_` prefix).
- `VITE_STRIPE_PUBLISHABLE_KEY` – client‑side publishable key (prefixed with `VITE_`).
- `FRONTEND_URL` – comma‑separated list of allowed origins for CORS.

Once you replace the placeholders above and verify the env vars, the checkout flow will be operational.
