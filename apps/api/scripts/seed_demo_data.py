#!/usr/bin/env python3
"""Create a deterministic, entirely synthetic IMMO-PILOT demo organization."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.auth import hash_password
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, SessionLocal, engine, ensure_legacy_columns
from app.models import (
    AccessToken, AgencyAppointment, AgencyComparable, AgencyContact, AgencyEstimate,
    AgencyListing, AgencyListingPublication, AgencyMandate, AgencyOpportunity,
    AgencySignatureEnvelope, AgencySignatureRecipient, AgencyTask, AgencyLeadEnrollment,
    AgencyLeadSequence, BankTransaction, BusinessCost, Contract, Document, DomainEvent,
    Expense, ExpenseCategory, ExchangeRate, Lease, Loan, MaintenanceWorkOrder,
    Membership, Organization, Property, Recommendation, RentCharge, RentPayment, Scenario,
    ServiceRequest, Site, Subscription, User,
)

SEED = 20261206
BASE_DATE = date(2026, 12, 1)


def _counts(db, organization_id: int) -> dict[str, int]:
    result = {}
    for model in (
        Site, Property, Contract, Expense, Lease, RentCharge, RentPayment, Document,
        AgencyContact, AgencyOpportunity, AgencyMandate, AgencyListing, ServiceRequest,
    ):
        result[model.__tablename__] = db.query(model).filter(
            model.organization_id == organization_id
        ).count()
    return result


def _remove_existing(db, organization: Organization) -> None:
    oid = organization.id
    # Tables without organization_id must be removed before their parent rows.
    envelope_ids = [row.id for row in db.query(AgencySignatureEnvelope).filter_by(organization_id=oid)]
    listing_ids = [row.id for row in db.query(AgencyListing).filter_by(organization_id=oid)]
    if envelope_ids:
        db.query(AgencySignatureRecipient).filter(
            AgencySignatureRecipient.envelope_id.in_(envelope_ids)
        ).delete(synchronize_session=False)
    if listing_ids:
        db.query(AgencyListingPublication).filter(
            AgencyListingPublication.listing_id.in_(listing_ids)
        ).delete(synchronize_session=False)
    direct_models = (
        ServiceRequest, RentPayment, RentCharge, Document, AgencyAppointment,
        AgencySignatureEnvelope, AgencyListing, AgencyLeadEnrollment, AgencyLeadSequence,
        AgencyTask, AgencyEstimate, AgencyComparable, AgencyMandate, AgencyOpportunity,
        AgencyContact, BankTransaction, BusinessCost, Contract, Expense, ExpenseCategory,
        ExchangeRate, Lease, Loan, MaintenanceWorkOrder, Recommendation, Scenario,
        Property, Site, Subscription, DomainEvent,
    )
    for model in direct_models:
        db.query(model).filter(model.organization_id == oid).delete(synchronize_session=False)
    user_ids = [row.user_id for row in db.query(Membership).filter_by(organization_id=oid)]
    db.query(Membership).filter_by(organization_id=oid).delete(synchronize_session=False)
    db.delete(organization)
    for user_id in user_ids:
        db.query(AccessToken).filter_by(user_id=user_id).delete(synchronize_session=False)
        db.query(User).filter_by(id=user_id).delete(synchronize_session=False)
    db.commit()


def _validate_output_path(output: str) -> Path:
    path = Path(output).expanduser()
    if path.suffix.lower() not in {".db", ".sqlite", ".sqlite3"}:
        raise ValueError("--output must use a SQLite filename ending in .db, .sqlite, or .sqlite3")
    if path.exists() and path.is_symlink():
        raise ValueError("--output must not be a symbolic link")
    path = path.resolve()
    if not path.parent.is_dir():
        raise ValueError(f"output directory does not exist: {path.parent}")
    if path.exists() and path.stat().st_size:
        with path.open("rb") as handle:
            if handle.read(16) != b"SQLite format 3\x00":
                raise ValueError("--output already exists and is not a SQLite database")
    configured = getattr(engine.url, "database", None)
    if configured and Path(configured).expanduser().resolve() == path:
        raise ValueError("--output must not point at the configured live database")
    return path


def seed(
    organization_name: str,
    size: str,
    reset: bool,
    *,
    target_engine=None,
    target_session_factory=None,
    output_path: Path | None = None,
) -> dict[str, object]:
    target_engine = target_engine or engine
    target_session_factory = target_session_factory or SessionLocal
    if not str(target_engine.url).startswith("sqlite"):
        raise RuntimeError("Demo seeding is restricted to local SQLite (DATABASE_URL must be sqlite://).")
    Base.metadata.create_all(bind=target_engine)
    ensure_legacy_columns(target_engine)
    scale = {"small": 6, "large": 48}[size]
    rng = random.Random(SEED + scale)
    email = f"demo-{hashlib.sha256(organization_name.encode()).hexdigest()[:10]}@example.invalid"
    password = "Demo-IMMO-PILOT-2026!"
    token = "demo-" + hashlib.sha256(f"{organization_name}:{size}".encode()).hexdigest()

    with target_session_factory() as db:
        existing = db.query(Organization).filter(Organization.name == organization_name).first()
        if existing and reset:
            _remove_existing(db, existing)
            existing = None
        if existing:
            result = {
                "status": "already_seeded",
                "organization": existing.name,
                "organization_id": existing.id,
                "counts": _counts(db, existing.id),
                "credentials": {"email": email, "password": password, "token": token},
            }
            if output_path:
                result["output_path"] = str(output_path)
            return result

        organization = Organization(name=organization_name, brand="AGENCY")
        db.add(organization)
        db.flush()
        user = User(email=email, full_name="Camille Démonstration", password_hash=hash_password(password))
        db.add(user)
        db.flush()
        db.add(Membership(
            user_id=user.id, organization_id=organization.id, role="administrateur",
            permissions=json.dumps(["*"]),
        ))
        db.add(AccessToken(
            token=token,
            user_id=user.id,
            expires_at=datetime.utcnow() + timedelta(hours=1),
        ))

        sites = []
        cities = [("Lyon", "69002", "12 rue des Tilleuls"), ("Nantes", "44000", "8 avenue du Parc"),
                  ("Bordeaux", "33000", "21 cours des Lumières"), ("Lille", "59000", "4 rue du Canal")]
        for index, (city, postal, street) in enumerate(cities):
            site = Site(
                organization_id=organization.id, name=f"Portefeuille {city}",
                code=f"S-{index + 1:02d}", site_type="residential",
            )
            db.add(site)
            db.flush()
            sites.append((site, city, postal, street))

        properties = []
        for index in range(scale):
            site, city, postal, street = sites[index % len(sites)]
            prop = Property(
                organization_id=organization.id, site_id=site.id,
                name=f"Résidence Démo {index + 1:03d}", brand="AGENCY",
                property_type=("Appartement" if index % 3 else "Maison"),
                address=f"{index + 1} {street}", city=city, postal_code=postal,
                surface_m2=round(42 + (index * 13.5) % 118, 1),
                status="occupied" if index % 5 else "available",
                ownership_mode="managed", acquisition_date=date(2018 + index % 6, 3, 15),
                estimated_value=185000 + index * 8750, construction_year=1975 + index % 35,
                occupant_count=1 + index % 4, notes="Jeu de données synthétique IMMO-PILOT.",
            )
            db.add(prop)
            db.flush()
            properties.append(prop)
            db.add(Contract(
                organization_id=organization.id, property_id=prop.id,
                contract_type="assurance_multirisque", supplier="Fournisseur Démo",
                reference=f"CTR-DEMO-{index + 1:04d}", start_date=date(2026, 1, 1),
                end_date=date(2026, 12, 31), amount=round(420 + index * 11.25, 2),
                payment_frequency="annual", status="active",
            ))
            db.add(Expense(
                organization_id=organization.id, property_id=prop.id,
                category="maintenance", description="Entretien préventif synthétique",
                supplier="Atelier Démo", amount_excl_tax=250 + index * 7,
                amount=300 + index * 8.4, expense_date=date(2026, 10, 10),
                payment_date=date(2026, 10, 18), status="paid",
            ))
            if index % 4 == 0:
                db.add(Loan(
                    organization_id=organization.id, property_id=prop.id,
                    lender="Banque Démo", name=f"Financement {index + 1:03d}",
                    principal=120000 + index * 1000, outstanding_principal=95000 + index * 850,
                    annual_rate=2.15, monthly_payment=820 + index * 5,
                    next_payment_date=date(2027, 1, 5), status="active",
                ))

        contacts = []
        for index in range(max(3, scale // 3)):
            contact = AgencyContact(
                organization_id=organization.id, full_name=f"Contact Synthétique {index + 1:02d}",
                email=f"contact-{index + 1:02d}@example.invalid", phone=f"+33 4 00 00 {index + 1:02d} 00",
                contact_type="owner" if index % 2 == 0 else "prospect", source="demo-fixture",
            )
            db.add(contact)
            db.flush()
            contacts.append(contact)
        mandates = []
        for index, prop in enumerate(properties[: max(2, scale // 2)]):
            contact = contacts[index % len(contacts)]
            opportunity = AgencyOpportunity(
                organization_id=organization.id, contact_id=contact.id, property_id=prop.id,
                title=f"Opportunité {prop.name}", stage=("mandate" if index % 2 else "qualification"),
                amount=prop.estimated_value, probability=60 if index % 2 else 30,
                expected_close=BASE_DATE + timedelta(days=14 + index),
            )
            db.add(opportunity)
            db.flush()
            mandate = AgencyMandate(
                organization_id=organization.id, property_id=prop.id, contact_id=contact.id,
                mandate_type="exclusive" if index % 2 else "simple", status="active",
                reference=f"MAND-DEMO-{index + 1:04d}", start_date=date(2026, 9, 1),
                end_date=date(2027, 3, 1), fee_percent=4.5,
            )
            db.add(mandate)
            db.flush()
            mandates.append(mandate)
            listing = AgencyListing(
                organization_id=organization.id, property_id=prop.id, mandate_id=mandate.id,
                title=f"{prop.property_type} lumineux — {prop.city}",
                description="Annonce fictive créée pour les démonstrations locales.",
                asking_price=prop.estimated_value, status="published", created_by=user.id,
            )
            db.add(listing)
            db.flush()
            db.add(AgencyListingPublication(
                listing_id=listing.id, portal="portail-demo", status="published",
                external_id=f"DEMO-{index + 1:04d}", published_at=datetime(2026, 11, 20),
            ))
            db.add(AgencyComparable(
                organization_id=organization.id, property_id=prop.id, source="synthetic-reference",
                address=prop.address, city=prop.city, surface_m2=prop.surface_m2 - 3,
                sale_price=prop.estimated_value * 0.96, transaction_date=date(2026, 6, 15),
                condition="good",
            ))
            db.add(AgencyEstimate(
                organization_id=organization.id, property_id=prop.id, method="comparables",
                low_value=prop.estimated_value * 0.92, central_value=prop.estimated_value,
                high_value=prop.estimated_value * 1.06, price_m2=prop.estimated_value / prop.surface_m2,
                comparable_count=1, confidence="medium", created_by=user.id,
            ))
            db.add(AgencyTask(
                organization_id=organization.id, contact_id=contact.id, opportunity_id=opportunity.id,
                mandate_id=mandate.id, title=f"Relancer {contact.full_name}", due_date=BASE_DATE + timedelta(days=3),
                priority="high" if index % 3 == 0 else "normal",
            ))

        sequence = AgencyLeadSequence(
            organization_id=organization.id, name="Séquence de suivi synthétique",
            steps=json.dumps([{"title": "Appel de qualification", "delay_days": 0},
                              {"title": "Envoyer la brochure", "delay_days": 2}]),
            created_by=user.id,
        )
        db.add(sequence)
        db.flush()
        for contact, opportunity in zip(contacts, [row for row in db.query(AgencyOpportunity).filter_by(organization_id=organization.id).limit(len(contacts))]):
            db.add(AgencyLeadEnrollment(
                organization_id=organization.id, sequence_id=sequence.id, contact_id=contact.id,
                opportunity_id=opportunity.id, next_action_at=datetime(2026, 12, 4),
            ))

        for index, prop in enumerate(properties):
            lease = Lease(
                organization_id=organization.id, property_id=prop.id,
                tenant_name=f"Locataire Synthétique {index + 1:03d}",
                tenant_email=(email if index == 0 else f"locataire-{index + 1:03d}@example.invalid"),
                monthly_rent=round(680 + index * 19.5, 2), start_date=date(2025, 1 + index % 6, 1),
                end_date=None, status="active",
            )
            db.add(lease)
            db.flush()
            for month in (10, 11, 12):
                charge = RentCharge(
                    organization_id=organization.id, lease_id=lease.id,
                    period_start=date(2026, month, 1), period_end=date(2026, month, 28 if month == 2 else 30),
                    due_date=date(2026, month, 5), rent_amount=lease.monthly_rent,
                    charges_amount=round(75 + index % 5 * 5, 2), total_amount=lease.monthly_rent + 75 + index % 5 * 5,
                    status="paid" if month < 12 else "due", receipt_number=f"QUITT-DEMO-{index + 1:03d}-{month}",
                )
                db.add(charge)
                db.flush()
                if month < 12:
                    db.add(RentPayment(
                        organization_id=organization.id, charge_id=charge.id, amount=charge.total_amount,
                        paid_at=datetime(2026, month, 4, 10), reference=f"VIR-DEMO-{index + 1:03d}-{month}",
                    ))
            db.add(ServiceRequest(
                organization_id=organization.id, property_id=prop.id, lease_id=lease.id,
                requester_user_id=user.id, title="Petite réparation synthétique",
                description="Demande fictive pour tester le portail locataire.",
                category="maintenance", priority="normal", status="open",
            ))
            db.add(Document(
                organization_id=organization.id, property_id=prop.id, filename=f"diagnostic-{index + 1:03d}.pdf",
                content_type="application/pdf", storage_path=f"demo/{organization.id}/diagnostic-{index + 1:03d}.pdf",
                size_bytes=18432 + index * 137, uploaded_by=user.id, retention_until=date(2031, 12, 31),
            ))
            db.add(MaintenanceWorkOrder(
                organization_id=organization.id, property_id=prop.id,
                title="Contrôle annuel fictif", description="Intervention synthétique.",
                supplier="Technicien Démo", priority="normal", due_date=date(2026, 12, 20),
                estimated_cost=180 + index * 4,
            ))

        db.add(Subscription(
            organization_id=organization.id, product="AGENCY", plan="agency-pro",
            status="trialing", current_period_end=date(2027, 1, 31),
        ))
        db.add(ExpenseCategory(organization_id=organization.id, name="maintenance"))
        db.add(BusinessCost(
            organization_id=organization.id, activity="Gestion locative", employee_count=3,
            amount=2400, period_start=date(2026, 12, 1), period_end=date(2026, 12, 31),
            notes="Coût fictif.",
        ))
        db.add(ExchangeRate(
            organization_id=organization.id, base_currency="EUR", quote_currency="CHF",
            rate=0.93, effective_date=BASE_DATE,
        ))
        db.add(Scenario(
            organization_id=organization.id, property_id=properties[0].id,
            name="Rénovation énergétique synthétique", reference_cost=12000,
            estimated_cost=10500, implementation_cost=9500, transition_cost=1000,
            analysis_months=24, status="draft",
        ))
        db.add(Recommendation(
            organization_id=organization.id, property_id=properties[0].id, brand="AGENCY",
            title="Comparer le contrat d'entretien", description="Suggestion fictive.",
            rule="expense_review", potential_saving=450, confidence="medium",
        ))
        db.commit()
        result = {
            "status": "seeded", "organization": organization.name, "organization_id": organization.id,
            "size": size, "counts": _counts(db, organization.id),
            "credentials": {"email": email, "password": password, "token": token},
        }
        if output_path:
            result["output_path"] = str(output_path)
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization", default="IMMO-PILOT Démo Synthétique")
    parser.add_argument("--size", choices=("small", "large"), default="small")
    parser.add_argument("--reset", action="store_true", help="supprime puis recrée cette organisation")
    parser.add_argument("--output", help="chemin d'une base SQLite autonome (synthetic data only)")
    args = parser.parse_args()
    try:
        if args.output:
            output_path = _validate_output_path(args.output)
            if output_path.exists() and args.reset:
                output_path.unlink()
            target_engine = create_engine(
                f"sqlite:///{output_path}",
                connect_args={"check_same_thread": False},
                pool_pre_ping=True,
            )
            target_session_factory = sessionmaker(
                bind=target_engine, autoflush=False, autocommit=False
            )
            result = seed(
                args.organization, args.size, args.reset,
                target_engine=target_engine,
                target_session_factory=target_session_factory,
                output_path=output_path,
            )
            target_engine.dispose()
        else:
            result = seed(args.organization, args.size, args.reset)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
