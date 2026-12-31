"""Bounded preview and idempotent commit of synthetic CSV requests."""

import csv
import io
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import Field, ValidationError
from sqlalchemy import insert, select, text

from app.modules.catalogue.models import offer_revision
from app.modules.crm.models import crm_import_batch, customer_request
from app.modules.crm.service import (
    Contact,
    RequestBody,
    StrictModel,
    catalogue_projection,
    create_request,
    hash_text,
)


class FieldMapping(StrictModel):
    email: str = Field(min_length=1, max_length=100)
    offer: str = Field(min_length=1, max_length=100)
    preferred_date: str | None = Field(default=None, max_length=100)


class ImportCommand(StrictModel):
    batch_id: UUID
    csv_text: str = Field(min_length=1, max_length=32000)
    mapping: FieldMapping
    dry_run: bool = True
    expected_plan_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


def read_csv(command: ImportCommand):
    try:
        reader = csv.DictReader(io.StringIO(command.csv_text, newline=""), strict=True)
        headers = reader.fieldnames or []
        fields = [v for v in command.mapping.model_dump().values() if v]
        if (
            len(headers) > 30
            or len(set(headers)) != len(headers)
            or len(set(fields)) != len(fields)
            or not set(fields).issubset(headers)
        ):
            raise HTTPException(422, "Invalid or ambiguous field mapping")
        result = []
        for number, row in enumerate(reader, 2):
            if number > 101:
                raise HTTPException(422, "Maximum 100 CSV data rows")
            result.append((number, row))
        if not result:
            raise HTTPException(422, "CSV contains no data")
        return result
    except csv.Error:
        raise HTTPException(422, "Invalid CSV") from None


def build_plan(db, scope, command):
    catalogue = {o["slug"]: o for o in catalogue_projection(db, scope, datetime.now(UTC))}
    accepted, rejected, seen = [], [], set()
    for number, row in read_csv(command):
        try:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Malformed row")
            email = Contact(email=row[command.mapping.email]).email
            slug = row[command.mapping.offer].strip()
            if slug not in catalogue:
                rejected.append({"row": number, "reason": "offer_unavailable"})
                continue
            item = catalogue[slug]
            raw_date = (
                row[command.mapping.preferred_date].strip()
                if command.mapping.preferred_date
                else ""
            )
            body = RequestBody(
                offer_revision=item["revision_id"],
                form_revision=item["form_revision"],
                contact={"email": email},
                answers={"preferred_date": raw_date or None},
                marketing_opt_in=False,
            )
            if (
                body.answers.preferred_date
                and body.answers.preferred_date
                < datetime.now(UTC).astimezone(ZoneInfo("Asia/Kolkata")).date()
            ):
                rejected.append({"row": number, "reason": "past_date"})
                continue
        except (ValueError, ValidationError):
            rejected.append({"row": number, "reason": "invalid_row"})
            continue
        # Exact same contact + exact offer is a possible duplicate, not a person merge.
        identity = (email, slug)
        duplicate = (
            identity in seen
            or db.execute(
                select(customer_request.c.id)
                .where(
                    customer_request.c.tenant_id == scope.tenant_id,
                    customer_request.c.branch_id == scope.branch_id,
                    customer_request.c.email == email,
                    customer_request.c.offer_id
                    == select(offer_revision.c.offer_id)
                    .where(
                        offer_revision.c.tenant_id == scope.tenant_id,
                        offer_revision.c.id == body.offer_revision,
                    )
                    .scalar_subquery(),
                )
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )
        seen.add(identity)
        if duplicate:
            rejected.append({"row": number, "reason": "possible_duplicate"})
        else:
            accepted.append((number, body))
    fingerprint = hash_text(
        json.dumps(
            {
                "batch": str(command.batch_id),
                "csv_hash": hash_text(command.csv_text),
                "mapping": command.mapping.model_dump(),
                "accepted": [(n, b.model_dump(mode="json")) for n, b in accepted],
                "rejected": rejected,
            },
            sort_keys=True,
        )
    )
    return accepted, rejected, fingerprint


def import_batch(db, scope, command):
    # The batch-level lock serializes commits/replays within the branch.
    key = f"csv-import:{scope.tenant_id}:{scope.branch_id}"
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": key})
    existing = db.execute(
        select(crm_import_batch.c.payload_hash, crm_import_batch.c.receipt).where(
            crm_import_batch.c.tenant_id == scope.tenant_id,
            crm_import_batch.c.branch_id == scope.branch_id,
            crm_import_batch.c.batch_key == command.batch_id,
        )
    ).one_or_none()
    digest = hash_text(json.dumps([command.csv_text, command.mapping.model_dump()], sort_keys=True))
    if existing:
        if existing.payload_hash != digest:
            raise HTTPException(409, "Batch ID reused with different CSV or mapping")
        return existing.receipt
    accepted, rejected, fingerprint = build_plan(db, scope, command)
    result = {
        "batch_id": str(command.batch_id),
        "plan_hash": fingerprint,
        "accepted": len(accepted),
        "rejected": rejected,
        "committed": False,
        # No raw contact or formula-bearing user strings in rejected export.
        "rejected_csv": "row,reason\n" + "".join(f"{r['row']},{r['reason']}\n" for r in rejected),
    }
    if command.dry_run:
        return result
    if command.expected_plan_hash != fingerprint:
        raise HTTPException(409, "Import preview changed; run dry-run again")
    references = []
    for number, body in accepted:
        receipt = create_request(db, scope, body, f"csv:{command.batch_id}:{number}", source="csv")
        references.append(str(receipt.reference))
    result.update(committed=True, references=references)
    db.execute(
        insert(crm_import_batch).values(
            id=uuid4(),
            tenant_id=scope.tenant_id,
            branch_id=scope.branch_id,
            batch_key=command.batch_id,
            payload_hash=digest,
            receipt=result,
        )
    )
    return result
