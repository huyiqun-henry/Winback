"""Webhook route handlers for Stripe, Shopify, and Calendly."""

import json
import os

import stripe
from fastapi import APIRouter, HTTPException, Request

from .db import get_db, upsert_contact
from .sequences import enqueue_sequence

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


# ---------------------------------------------------------------------------
# Stripe — invoice.payment_failed
# ---------------------------------------------------------------------------

@router.post("/payment-failed")
async def stripe_payment_failed(request: Request):
    """Handle Stripe invoice.payment_failed webhook (with signature verification)."""
    body = await request.body()
    sig = request.headers.get("Stripe-Signature", "")
    endpoint_secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")

    # No secret = simulated mode (for demo/testing)
    if not endpoint_secret:
        data = json.loads(body)
        db = get_db()
        contact_id = upsert_contact(db, data["email"], data.get("name", ""), {
            "plan_name": data.get("plan_name", "Pro Plan"),
            "update_url": data.get("update_url", "https://app.example.com/billing"),
        })
        db.execute("INSERT INTO events (contact_id, trigger_type, payload) VALUES (?,?,?)",
                   (contact_id, "payment_failed", json.dumps(data)))
        enqueue_sequence(db, contact_id, "payment_failed")
        db.close()
        return {"ok": True, "trigger": "payment_failed", "mode": "simulated"}

    # Verify Stripe signature
    try:
        event = stripe.Webhook.construct_event(body, sig, endpoint_secret)
    except stripe.error.SignatureVerificationError:
        raise HTTPException(401, "Invalid Stripe signature")
    except ValueError:
        raise HTTPException(400, "Invalid payload")

    if event["type"] == "invoice.payment_failed":
        invoice = event["data"]["object"]
        email = invoice.get("customer_email") or ""
        name = invoice.get("customer_name") or ""

        # Test mode fallback: fetch from customer object
        if not email and invoice.get("customer"):
            try:
                stripe.api_key = os.getenv("STRIPE_API_KEY", "")
                customer = stripe.Customer.retrieve(invoice["customer"])
                email = customer.get("email") or ""
                name = name or customer.get("name") or ""
            except Exception:
                pass

        if not email:
            email = f"customer_{invoice.get('customer', 'unknown')[:8]}@stripe-test.local"
            name = name or "Stripe Customer"

        plan_name = ""
        lines = invoice.get("lines", {}).get("data", [])
        if lines:
            plan_name = lines[0].get("description", "your subscription")

        db = get_db()
        contact_id = upsert_contact(db, email, name, {
            "plan_name": plan_name or "your subscription",
            "update_url": invoice.get("hosted_invoice_url", ""),
            "amount_due": f"${invoice.get('amount_due', 0) / 100:.2f}",
        })
        db.execute("INSERT INTO events (contact_id, trigger_type, payload) VALUES (?,?,?)",
                   (contact_id, "payment_failed", json.dumps({"stripe_event_id": event["id"], "email": email})))
        enqueue_sequence(db, contact_id, "payment_failed")
        db.close()
        return {"ok": True, "trigger": "payment_failed", "contact": email}

    return {"ok": True, "ignored": event["type"]}


# ---------------------------------------------------------------------------
# Shopify — cart abandonment
# ---------------------------------------------------------------------------

@router.post("/cart-abandon")
async def shopify_cart_abandon(request: Request):
    """Handle Shopify checkout webhook (simulated for MVP)."""
    data = await request.json()
    db = get_db()
    contact_id = upsert_contact(db, data["email"], data.get("name", ""), {
        "items": data.get("items", "your items"),
        "cart_total": data.get("cart_total", "$0"),
        "cart_url": data.get("cart_url", "https://shop.example.com/cart/recover"),
    })
    db.execute("INSERT INTO events (contact_id, trigger_type, payload) VALUES (?,?,?)",
               (contact_id, "cart_abandon", json.dumps(data)))
    enqueue_sequence(db, contact_id, "cart_abandon")
    db.close()
    return {"ok": True, "trigger": "cart_abandon", "contact": data["email"]}


# ---------------------------------------------------------------------------
# Calendly — no-show
# ---------------------------------------------------------------------------

@router.post("/no-show")
async def calendly_no_show(request: Request):
    """Handle Calendly no-show webhook (simulated for MVP)."""
    data = await request.json()
    db = get_db()
    contact_id = upsert_contact(db, data["email"], data.get("name", ""), {
        "reschedule_url": data.get("reschedule_url", "https://calendly.com/reschedule"),
    })
    db.execute("INSERT INTO events (contact_id, trigger_type, payload) VALUES (?,?,?)",
               (contact_id, "no_show", json.dumps(data)))
    enqueue_sequence(db, contact_id, "no_show")
    db.close()
    return {"ok": True, "trigger": "no_show", "contact": data["email"]}


# ---------------------------------------------------------------------------
# Conversion — cancel pending sends
# ---------------------------------------------------------------------------

@router.post("/converted")
async def customer_converted(request: Request):
    """Customer converted — cancel all pending follow-ups."""
    data = await request.json()
    db = get_db()
    row = db.execute("SELECT id FROM contacts WHERE email=?", (data["email"],)).fetchone()
    if row:
        db.execute("UPDATE sends SET status='cancelled' WHERE contact_id=? AND status='pending'", (row["id"],))
        db.commit()
    db.close()
    return {"ok": True, "cancelled": True}
