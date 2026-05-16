"""Dashboard API routes."""

import json
from datetime import datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .db import get_db, upsert_contact
from .sequences import SEQUENCES, enqueue_sequence

router = APIRouter(prefix="/api", tags=["api"])

DEMO_DATA = {
    "cart_abandon": {"email": "sarah@example.com", "name": "Sarah", "items": "Nike Air Max 90", "cart_total": "$129.99", "cart_url": "https://shop.example.com/cart/abc123"},
    "payment_failed": {"email": "mike@startup.io", "name": "Mike", "plan_name": "Growth Plan ($49/mo)", "update_url": "https://app.example.com/billing/update"},
    "no_show": {"email": "alex@agency.co", "name": "Alex", "reschedule_url": "https://calendly.com/demo/reschedule-xyz"},
}


@router.get("/stats")
async def stats():
    db = get_db()
    r = {
        "contacts": db.execute("SELECT COUNT(*) as c FROM contacts").fetchone()["c"],
        "events": db.execute("SELECT COUNT(*) as c FROM events").fetchone()["c"],
        "sent": db.execute("SELECT COUNT(*) as c FROM sends WHERE status='sent'").fetchone()["c"],
        "pending": db.execute("SELECT COUNT(*) as c FROM sends WHERE status='pending'").fetchone()["c"],
        "cancelled": db.execute("SELECT COUNT(*) as c FROM sends WHERE status='cancelled'").fetchone()["c"],
    }
    db.close()
    return r


@router.get("/sends")
async def list_sends():
    db = get_db()
    rows = db.execute(
        "SELECT s.*, c.email, c.name FROM sends s "
        "JOIN contacts c ON s.contact_id=c.id ORDER BY s.created_at DESC LIMIT 50"
    ).fetchall()
    db.close()
    return [dict(r) for r in rows]


@router.get("/events")
async def list_events():
    db = get_db()
    rows = db.execute(
        "SELECT e.*, c.email, c.name FROM events e "
        "JOIN contacts c ON e.contact_id=c.id ORDER BY e.created_at DESC LIMIT 50"
    ).fetchall()
    db.close()
    return [dict(r) for r in rows]


@router.get("/sequences")
async def list_sequences():
    return {k: {"name": v["name"], "steps": len(v["steps"])} for k, v in SEQUENCES.items()}


@router.post("/simulate/{trigger_type}")
async def simulate_trigger(trigger_type: str):
    """Fire a demo trigger."""
    if trigger_type not in DEMO_DATA:
        return JSONResponse({"error": f"Unknown trigger: {trigger_type}"}, 400)
    data = DEMO_DATA[trigger_type]
    db = get_db()
    meta = {k: v for k, v in data.items() if k not in ("email", "name")}
    contact_id = upsert_contact(db, data["email"], data["name"], meta)
    db.execute("INSERT INTO events (contact_id, trigger_type, payload) VALUES (?,?,?)",
               (contact_id, trigger_type, json.dumps(data)))
    enqueue_sequence(db, contact_id, trigger_type)
    db.close()
    return {"ok": True, "trigger": trigger_type, "contact": data["email"]}


@router.post("/flush")
async def flush_sends():
    """Force-send all pending messages now (demo helper)."""
    db = get_db()
    db.execute("UPDATE sends SET scheduled_at=? WHERE status='pending'",
               (datetime.utcnow().isoformat(),))
    db.commit()
    db.close()
    return {"ok": True, "message": "All pending sends moved to now — will process in ~10s"}
