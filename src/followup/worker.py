"""Background send worker with optional LLM personalization."""

import asyncio
import json
import os
from datetime import datetime

from .db import get_db
from .sequences import SEQUENCES


async def personalize(template: str, contact_meta: dict, name: str) -> str:
    """Render template with context. Uses LLM rewrite if OPENAI_API_KEY is set."""
    rendered = template
    for key, val in contact_meta.items():
        rendered = rendered.replace(f"{{{key}}}", str(val))
    rendered = rendered.replace("{name}", name or "there")

    api_key = os.getenv("OPENAI_API_KEY", "")
    if api_key and not api_key.startswith("sk-xxx"):
        try:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=api_key)
            resp = await client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "Rewrite this follow-up email to sound natural and personal. Keep it short (2-3 sentences). Don't be salesy. Keep all URLs intact."},
                    {"role": "user", "content": rendered},
                ],
                max_tokens=200,
            )
            return resp.choices[0].message.content
        except Exception:
            pass
    return rendered


async def send_worker():
    """Process due sends every 10 seconds."""
    while True:
        await asyncio.sleep(10)
        db = get_db()
        now = datetime.utcnow().isoformat()
        rows = db.execute(
            "SELECT s.*, c.email, c.name, c.metadata FROM sends s "
            "JOIN contacts c ON s.contact_id=c.id "
            "WHERE s.status='pending' AND s.scheduled_at<=? LIMIT 50",
            (now,),
        ).fetchall()
        for row in rows:
            meta = json.loads(row["metadata"])
            seq = SEQUENCES.get(row["trigger_type"], {})
            steps = seq.get("steps", [])
            template = steps[row["step_index"]]["template"] if row["step_index"] < len(steps) else ""
            content = await personalize(template, meta, row["name"])
            db.execute(
                "UPDATE sends SET status='sent', sent_at=?, content=? WHERE id=?",
                (datetime.utcnow().isoformat(), content, row["id"]),
            )
            print(f"📧 SENT [{row['channel']}] to {row['email']}: {content[:80]}...")
        db.commit()
        db.close()
