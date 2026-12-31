"""Offline synthetic seed/disable tool. No runtime catalogue writes."""

import argparse
from datetime import UTC, datetime
from uuid import UUID, uuid4, uuid5

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.database import build_engine
from app.core.settings import get_settings
from app.modules.catalogue.models import (
    branch_offer,
    form_revision,
    media_asset,
    modifier,
    offer,
    offer_revision,
    variant,
)
from app.modules.identity.models import branches

PACKS = {
    "salon": (
        ("haircut", "Haircut", 45000, 45),
        ("beard-service", "Beard service", 25000, 20),
        ("bridal-consultation", "Bridal consultation", None, 30),
    ),
    "gym": (("trial-class", "Trial class", 0, 45),),
}


def seed(db: Session, tenant: UUID, branch: UUID, pack: str) -> None:
    # A row lock serializes seeds within a tenant's branch. Unique keys also
    # protect concurrent seeds across different branches of the same tenant.
    if not db.execute(
        select(branches.c.id)
        .where(branches.c.tenant_id == tenant, branches.c.id == branch)
        .with_for_update()
    ).scalar_one_or_none():
        raise ValueError("Unknown tenant/branch")
    now = datetime.now(UTC)
    for slug, name, price, duration in PACKS[pack]:
        oid = uuid5(tenant, f"catalogue:{slug}")
        rid = uuid5(oid, "revision:1")
        db.execute(
            pg_insert(offer)
            .values(id=oid, tenant_id=tenant, slug=slug)
            .on_conflict_do_nothing(index_elements=["tenant_id", "slug"])
        )
        # Lock the parent before constructing a snapshot. A repeated seed
        # cannot change a published revision or overwrite a disabled assignment.
        actual_id = db.execute(
            select(offer.c.id)
            .where(offer.c.tenant_id == tenant, offer.c.slug == slug)
            .with_for_update()
        ).scalar_one()
        if actual_id != oid:
            raise ValueError("Seed slug conflicts with a non-demo catalogue")
        if (
            db.execute(
                select(offer_revision.c.id).where(
                    offer_revision.c.tenant_id == tenant, offer_revision.c.id == rid
                )
            ).scalar_one_or_none()
            is None
        ):
            db.execute(
                insert(offer_revision).values(
                    id=rid,
                    tenant_id=tenant,
                    offer_id=oid,
                    version=1,
                    name=name,
                    currency="INR",
                    price_minor=price,
                    tax_treatment="not_applicable",
                    duration_minutes=duration,
                    availability_mode="enquiry" if price is None else "fixed",
                )
            )
            child = dict(tenant_id=tenant, offer_id=oid, revision_id=rid)
            db.execute(
                insert(form_revision).values(
                    **child,
                    id=uuid5(rid, "form:1"),
                    version=1,
                    fields=[{"key": "preferred_date", "type": "date", "required": False}],
                )
            )
            if slug == "haircut":
                db.execute(
                    insert(variant).values(
                        **child,
                        id=uuid5(rid, "variant:standard"),
                        label="Standard",
                        price_delta_minor=0,
                        duration_delta_minutes=0,
                        enabled=True,
                    )
                )
                db.execute(
                    insert(modifier).values(
                        **child,
                        id=uuid5(rid, "modifier:wash"),
                        label="Hair wash",
                        price_delta_minor=10000,
                        duration_delta_minutes=10,
                        enabled=True,
                    )
                )
            db.execute(
                update(offer_revision)
                .where(offer_revision.c.tenant_id == tenant, offer_revision.c.id == rid)
                .values(published_at=now)
            )
        db.execute(
            pg_insert(branch_offer)
            .values(
                tenant_id=tenant,
                branch_id=branch,
                offer_id=oid,
                revision_id=rid,
                enabled=True,
                active_from=now,
            )
            .on_conflict_do_nothing()
        )


def disable(db: Session, tenant: UUID, branch: UUID, slug: str) -> None:
    oid = select(offer.c.id).where(offer.c.tenant_id == tenant, offer.c.slug == slug)
    result = db.execute(
        update(branch_offer)
        .where(
            branch_offer.c.tenant_id == tenant,
            branch_offer.c.branch_id == branch,
            branch_offer.c.offer_id.in_(oid),
        )
        .values(enabled=False)
    )
    if result.rowcount != 1:
        raise ValueError("Unknown branch offer")


def revise_price(
    db: Session, tenant: UUID, branch: UUID, slug: str, expected_version: int, price: int
) -> UUID:
    """Publish a new immutable snapshot and switch just the selected branch."""
    if not 0 <= price <= 2**63 - 1:
        raise ValueError("Price must be nonnegative integer minor units")
    oid = db.execute(
        select(offer.c.id)
        .where(offer.c.tenant_id == tenant, offer.c.slug == slug)
        .with_for_update()
    ).scalar_one_or_none()
    if oid is None:
        raise ValueError("Unknown branch offer")
    assignment = (
        db.execute(
            select(branch_offer)
            .where(
                branch_offer.c.tenant_id == tenant,
                branch_offer.c.branch_id == branch,
                branch_offer.c.offer_id == oid,
            )
            .with_for_update()
        )
        .mappings()
        .one_or_none()
    )
    if assignment is None:
        raise ValueError("Unknown branch offer")
    revision = (
        db.execute(
            select(offer_revision).where(
                offer_revision.c.tenant_id == tenant,
                offer_revision.c.id == assignment["revision_id"],
            )
        )
        .mappings()
        .one()
    )
    if revision["version"] != expected_version:
        raise ValueError("Revision conflict: reload before changing price")
    if revision["availability_mode"] != "fixed":
        raise ValueError("Enquiry-only offers have no fixed price")
    version = (
        db.execute(
            select(func.max(offer_revision.c.version)).where(
                offer_revision.c.tenant_id == tenant,
                offer_revision.c.offer_id == oid,
            )
        ).scalar_one()
        + 1
    )
    rid = uuid4()
    values = dict(revision)
    values.pop("created_at")
    values.update(id=rid, version=version, price_minor=price, published_at=None)
    db.execute(insert(offer_revision).values(**values))
    for table in (variant, modifier, media_asset, form_revision):
        for child in (
            db.execute(
                select(table).where(
                    table.c.tenant_id == tenant,
                    table.c.offer_id == oid,
                    table.c.revision_id == revision["id"],
                )
            )
            .mappings()
            .all()
        ):
            values = dict(child)
            values.pop("created_at")
            values.update(id=uuid4(), revision_id=rid)
            db.execute(insert(table).values(**values))
    now = datetime.now(UTC)
    db.execute(update(offer_revision).where(offer_revision.c.id == rid).values(published_at=now))
    db.execute(
        update(branch_offer)
        .where(
            branch_offer.c.tenant_id == tenant,
            branch_offer.c.branch_id == branch,
            branch_offer.c.offer_id == oid,
        )
        .values(revision_id=rid)
    )
    return rid


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["seed", "disable", "revise-price"])
    parser.add_argument("tenant", type=UUID)
    parser.add_argument("branch", type=UUID)
    parser.add_argument("value", help="Seed pack (salon/gym) or offer slug")
    parser.add_argument("--expected-version", type=int)
    parser.add_argument("--price-minor", type=int)
    args = parser.parse_args()
    if args.action == "seed" and args.value not in PACKS:
        parser.error("Choose salon or gym")
    if args.action == "revise-price" and (
        args.expected_version is None or args.price_minor is None
    ):
        parser.error("revise-price requires --expected-version and --price-minor")
    engine = build_engine(get_settings(), migration=True)
    try:
        with Session(engine) as db, db.begin():
            if args.action == "seed":
                seed(db, args.tenant, args.branch, args.value)
            elif args.action == "disable":
                disable(db, args.tenant, args.branch, args.value)
            else:
                revise_price(
                    db,
                    args.tenant,
                    args.branch,
                    args.value,
                    args.expected_version,
                    args.price_minor,
                )
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    finally:
        engine.dispose()
    print("Synthetic catalogue operation completed.")


if __name__ == "__main__":
    main()
