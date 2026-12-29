"""Loopback-only disposable demo. Not production middleware or persistence."""
from dataclasses import asdict
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, UUID4
from phase0.config import load_packs
from phase0.domain import Lead, State, STAFF

class CreateLead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: UUID4
    pack: Literal["salon", "gym"]
    intake: dict[str, str]

class ChangeState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: State
    staff: Literal["Demo staff A", "Demo staff B"] | None = None

def create_app() -> FastAPI:
    app = FastAPI(title="GrowthPlatform synthetic demo")
    packs = load_packs()
    lock = Lock()
    leads: dict[int, Lead] = {}
    # Original creation response stored for consistent replays.
    idempotency = {}
    static = Path(__file__).parent

    def render(lead: Lead) -> dict:
        return {**asdict(lead), "pending": lead.pending,
                "outcome": packs[lead.pack].outcome}

    @app.get("/")
    def home():
        return FileResponse(static / "demo.html")

    @app.get("/demo.js")
    def javascript():
        return FileResponse(static / "demo.js", media_type="text/javascript")

    @app.get("/api/packs")
    def list_packs():
        return [p.model_dump() for p in packs.values()]

    @app.get("/api/leads")
    def queue():
        with lock:
            return [render(lead) for lead in leads.values()]

    @app.post("/api/leads", status_code=201)
    def create(request: CreateLead):
        try:
            intake = packs[request.pack].validate_intake(request.intake)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        signature = (request.pack, intake)
        with lock:
            if request.key in idempotency:
                old_signature, original = idempotency[request.key]
                if signature != old_signature:
                    raise HTTPException(409, "Idempotency key payload conflict")
                return original
            # Limit memory and intentionally do not accept real data.
            if len(leads) >= 100:
                raise HTTPException(409, "Demo full; restart to clear")
            lead = Lead(len(leads) + 1, request.pack, intake, packs[request.pack].version)
            leads[lead.id] = lead
            result = render(lead)
            idempotency[request.key] = (signature, result)
            return result

    @app.post("/api/leads/{lead_id}/transition")
    def transition(lead_id: int, request: ChangeState):
        with lock:
            if lead_id not in leads:
                raise HTTPException(404, "Demo lead not found")
            try:
                new = leads[lead_id].transition(request.target, request.staff)
            except ValueError as e:
                raise HTTPException(409, str(e)) from e
            leads[lead_id] = new
            return render(new)

    @app.get("/api/leads/{lead_id}/preview")
    def preview(lead_id: int):
        with lock:
            if lead_id not in leads:
                raise HTTPException(404, "Demo lead not found")
            lead = leads[lead_id]
            if not lead.pending or lead.staff is None:
                raise HTTPException(409, "Assign a pending lead first")
            return {"preview": packs[lead.pack].preview, "sent": False}

    @app.get("/api/summary")
    def summary():
        with lock:
            return {"total": len(leads),
                    "pending": sum(lead.pending for lead in leads.values()),
                    "won": sum(lead.state == State.WON for lead in leads.values()),
                    "lost": sum(lead.state == State.LOST for lead in leads.values()),
                    "simulated": True}

    return app

app = create_app()
