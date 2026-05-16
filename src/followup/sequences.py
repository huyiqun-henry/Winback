"""Sequence templates and scheduling engine."""

import sqlite3
from datetime import datetime, timedelta

SEQUENCES = {
    "cart_abandon": {
        "name": "Cart Abandonment Recovery",
        "steps": [
            {"delay_minutes": 30, "channel": "email",
             "template": "Hey {name}, you left {items} in your cart ({cart_total}). Still thinking it over? Here's your cart: {cart_url}"},
            {"delay_minutes": 1440, "channel": "email",
             "template": "Quick follow-up — your {items} are still waiting. Most people who come back within 24h complete their purchase. {cart_url}"},
            {"delay_minutes": 4320, "channel": "email",
             "template": "Last heads-up about your cart with {items}. We'll release the reserved stock after today. {cart_url}"},
        ],
    },
    "payment_failed": {
        "name": "Failed Payment Recovery",
        "steps": [
            {"delay_minutes": 5, "channel": "email",
             "template": "Hi {name}, your payment for {plan_name} didn't go through — usually it's an expired card. Update here: {update_url}"},
            {"delay_minutes": 2880, "channel": "email",
             "template": "Your {plan_name} subscription is at risk of cancellation. Update your payment method to keep access: {update_url}"},
        ],
    },
    "no_show": {
        "name": "Meeting No-Show Follow-Up",
        "steps": [
            {"delay_minutes": 60, "channel": "email",
             "template": "Hey {name}, missed you on our call today! No worries — want to reschedule? {reschedule_url}"},
            {"delay_minutes": 4320, "channel": "email",
             "template": "Still interested in chatting, {name}? Happy to find a time that works better: {reschedule_url}"},
        ],
    },
}


def enqueue_sequence(db: sqlite3.Connection, contact_id: int, trigger_type: str):
    """Cancel existing pending sends for this contact+trigger, schedule new sequence."""
    db.execute(
        "UPDATE sends SET status='cancelled' WHERE contact_id=? AND trigger_type=? AND status='pending'",
        (contact_id, trigger_type),
    )
    seq = SEQUENCES.get(trigger_type)
    if not seq:
        return
    now = datetime.utcnow()
    for i, step in enumerate(seq["steps"]):
        send_at = now + timedelta(minutes=step["delay_minutes"])
        db.execute(
            "INSERT INTO sends (contact_id, trigger_type, step_index, scheduled_at, channel) VALUES (?,?,?,?,?)",
            (contact_id, trigger_type, i, send_at.isoformat(), step["channel"]),
        )
    db.commit()
