# Winback

**Winback** — recover missed deals with smart, timed email sequences triggered by real events from Stripe, Shopify, and Calendly.

No complex automation chains. No Zapier. Just connect your tools and start recovering revenue.

---

## What It Does

When a customer abandons a cart, misses a payment, or no-shows a meeting, Winback automatically sends a personalized recovery sequence:

```
Customer abandons cart
    → 30 min later: "Hey Sarah, you left Nike Air Max 90 in your cart..."
    → 24 hours later: "Quick follow-up — your items are still waiting..."
    → 3 days later: "Last heads-up — we'll release reserved stock today."

Customer completes purchase
    → All pending follow-ups cancelled instantly ✓
```

---

## Features

- **3 trigger types** — cart abandonment (Shopify), failed payments (Stripe), meeting no-shows (Calendly)
- **Multi-step sequences** — timed follow-ups with configurable delays
- **Smart cancellation** — auto-stops sequences when customer converts
- **LLM personalization** — optional GPT-4o-mini rewrite for natural-sounding emails
- **Real Stripe integration** — verified webhook signatures, production-ready
- **Dashboard** — live stats, send history, trigger simulation
- **Zero config** — works out of the box with demo mode; add API keys for real integrations

---

## Screenshot

![Dashboard](docs/dashboard.png)

---

## Quick Start

```bash
git clone <repo-url> winback
cd winback

# Install
uv venv .venv && source .venv/bin/activate
uv pip install -e "."

# Run
winback
# → http://127.0.0.1:8000
```

Open the dashboard, click trigger buttons, watch sequences fire.

---

## Project Structure

```
winback/
├── pyproject.toml              # Package metadata, dependencies, entry point
├── .env.example                # Environment variable template
├── README.md
├── LICENSE
├── .gitignore
└── src/followup/
    ├── __init__.py
    ├── cli.py                  # CLI entry point (winback command)
    ├── app.py                  # FastAPI app assembly + lifespan
    ├── db.py                   # SQLite database init + helpers
    ├── sequences.py            # Sequence templates + scheduling engine
    ├── webhooks.py             # Webhook handlers (Stripe, Shopify, Calendly)
    ├── worker.py               # Background send worker + LLM personalization
    ├── api.py                  # Dashboard API routes
    └── static/
        └── index.html          # Dashboard UI
```

---

## Configuration

Copy `.env.example` to `.env` and fill in your keys:

```bash
cp .env.example .env
```

| Variable | Required | Description |
|----------|----------|-------------|
| `STRIPE_WEBHOOK_SECRET` | For Stripe | Webhook signing secret (from `stripe listen`) |
| `STRIPE_API_KEY` | For Stripe | Secret key (`sk_test_...` or `sk_live_...`) |
| `OPENAI_API_KEY` | No | Enables LLM personalization of emails |
| `FOLLOWUP_DB` | No | SQLite path (default: `/tmp/winback.db`) |

---

## Stripe Integration (Real Webhooks)

### Setup

1. Install Stripe CLI: https://stripe.com/docs/stripe-cli
2. Login: `stripe login`
3. Forward events to your app:

```bash
stripe listen --forward-to http://localhost:8000/webhooks/payment-failed
# Prints: Your webhook signing secret is whsec_...
# Copy that to .env as STRIPE_WEBHOOK_SECRET
```

4. Trigger a test event:

```bash
stripe trigger invoice.payment_failed
```

5. Watch the dashboard — contact created, sequence enqueued, emails sent.

### Production

Register the webhook in Stripe Dashboard → Developers → Webhooks:
- URL: `https://your-domain.com/webhooks/payment-failed`
- Events: `invoice.payment_failed`

---

## API Reference

### Webhook Endpoints

| Endpoint | Method | Source | Description |
|----------|--------|--------|-------------|
| `/webhooks/payment-failed` | POST | Stripe | Handles `invoice.payment_failed` with signature verification |
| `/webhooks/cart-abandon` | POST | Shopify | Handles cart abandonment |
| `/webhooks/no-show` | POST | Calendly | Handles meeting no-shows |
| `/webhooks/converted` | POST | Any | Cancels pending sends for a contact |

### Dashboard API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/stats` | GET | Counts: contacts, events, sent, pending, cancelled |
| `/api/sends` | GET | Recent sends with status and content |
| `/api/events` | GET | Recent trigger events |
| `/api/sequences` | GET | Available sequence templates |
| `/api/simulate/{type}` | POST | Fire a demo trigger (`cart_abandon`, `payment_failed`, `no_show`) |
| `/api/flush` | POST | Force-send all pending messages now (demo helper) |

### Webhook Payload Examples

```bash
# Shopify cart abandon
curl -X POST http://localhost:8000/webhooks/cart-abandon \
  -H "Content-Type: application/json" \
  -d '{"email":"jane@test.com","name":"Jane","items":"Blue Hoodie","cart_total":"$59.99","cart_url":"https://shop.com/cart/xyz"}'

# Stripe payment failed (simulated, no signature)
curl -X POST http://localhost:8000/webhooks/payment-failed \
  -H "Content-Type: application/json" \
  -d '{"email":"bob@test.com","name":"Bob","plan_name":"Pro ($29/mo)","update_url":"https://app.com/billing"}'

# Calendly no-show
curl -X POST http://localhost:8000/webhooks/no-show \
  -H "Content-Type: application/json" \
  -d '{"email":"lisa@test.com","name":"Lisa","reschedule_url":"https://cal.com/reschedule/abc"}'

# Customer converted (cancels pending sends)
curl -X POST http://localhost:8000/webhooks/converted \
  -H "Content-Type: application/json" \
  -d '{"email":"jane@test.com"}'
```

---

## Sequence Templates

### Cart Abandonment (3 steps)

| Step | Delay | Message |
|------|-------|---------|
| 1 | 30 min | "Hey {name}, you left {items} in your cart..." |
| 2 | 24 hours | "Quick follow-up — your {items} are still waiting..." |
| 3 | 3 days | "Last heads-up about your cart..." |

### Failed Payment (2 steps)

| Step | Delay | Message |
|------|-------|---------|
| 1 | 5 min | "Hi {name}, your payment for {plan_name} didn't go through..." |
| 2 | 48 hours | "Your {plan_name} subscription is at risk..." |

### Meeting No-Show (2 steps)

| Step | Delay | Message |
|------|-------|---------|
| 1 | 1 hour | "Hey {name}, missed you on our call today..." |
| 2 | 3 days | "Still interested in chatting, {name}?..." |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  Webhook Sources                                             │
│  Stripe / Shopify / Calendly                                 │
└──────────────────────┬──────────────────────────────────────┘
                       │ POST /webhooks/*
                       ▼
┌─────────────────────────────────────────────────────────────┐
│  webhooks.py — Signature verification + payload extraction   │
└──────────────────────┬──────────────────────────────────────┘
                       │ upsert_contact + enqueue_sequence
                       ▼
┌─────────────────────────────────────────────────────────────┐
│  sequences.py — Schedule multi-step sends with delays        │
│  db.py — SQLite (contacts, events, sends)                    │
└──────────────────────┬──────────────────────────────────────┘
                       │ sends table (status=pending, scheduled_at)
                       ▼
┌─────────────────────────────────────────────────────────────┐
│  worker.py — Polls every 10s, personalizes, "sends"          │
│  (Console output for MVP; plug in SendGrid for production)   │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│  📧 Email delivered (or printed to console in MVP)           │
└─────────────────────────────────────────────────────────────┘
```

---

## Development

```bash
# Install with dev dependencies
uv pip install -e ".[dev]"

# Run with auto-reload
uvicorn followup.app:app --reload

# Run tests
pytest
```

---

## Roadmap to Production

| Feature | Status | Next Step |
|---------|--------|-----------|
| Stripe webhook (real) | ✅ Done | Deploy with production webhook URL |
| Shopify webhook | 🔲 Simulated | Add OAuth + HMAC verification |
| Calendly webhook | 🔲 Simulated | Add PAT + signature verification |
| Email delivery | 🔲 Console only | Integrate SendGrid or Resend |
| LLM personalization | ✅ Optional | Works with OpenAI key |
| Multi-tenancy | 🔲 Single user | Add tenant_id to all tables |
| Auth | 🔲 None | Add JWT or API key auth |
| Postgres | 🔲 SQLite | Migrate when >1000 contacts |
| Revenue tracking | 🔲 Not yet | Track conversions → show $ recovered |
| A/B testing | 🔲 Not yet | Multiple templates per step |

---

## License

MIT
