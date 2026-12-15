from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Expense, Property
from ..schemas import (
    BenchmarkResponse,
    BRANDS,
    EnergyComparison,
    EnergyOffer,
    InsuranceComparison,
    InsuranceOffer,
)
from ..tenancy import TenantContext, get_tenant_context, site_scope

router = APIRouter(prefix="/api/v1", tags=["comparators"])


@router.post("/comparators/insurance", response_model=list[InsuranceComparison])
def compare_insurance(offers: list[InsuranceOffer] = Body(..., max_length=100)):
    return sorted(
        (
            InsuranceComparison(
                provider=offer.provider,
                annual_premium=offer.annual_premium,
                expected_claim_cost=round(offer.deductible * offer.expected_claims, 2),
                first_year_cost=round(offer.annual_premium + offer.deductible * offer.expected_claims, 2),
                coverage_score=offer.coverage_score,
            )
            for offer in offers
        ),
        key=lambda item: (item.first_year_cost, -item.coverage_score),
    )


@router.post("/comparators/energy", response_model=list[EnergyComparison])
def compare_energy(offers: list[EnergyOffer] = Body(..., max_length=100)):
    return sorted(
        (
            EnergyComparison(
                provider=offer.provider,
                annual_cost=offer.annual_cost,
                setup_cost=offer.setup_cost,
                first_year_cost=round(offer.annual_cost + offer.setup_cost, 2),
                renewable_score=offer.renewable_score,
            )
            for offer in offers
        ),
        key=lambda item: (item.first_year_cost, -item.renewable_score),
    )


@router.get("/benchmarks/costs", response_model=BenchmarkResponse)
def cost_benchmark(
    brand: str = Query(default="BUSINESS"),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    brand = brand.upper()
    if brand not in BRANDS:
        from fastapi import HTTPException
        raise HTTPException(400, "Marque inconnue.")
    properties = db.query(Property).filter(Property.brand == brand, Property.archived.is_(False)).all()
    expenses = db.query(Expense).join(Property, Expense.property_id == Property.id).filter(
        Expense.currency == "EUR",
        Property.brand == brand,
        Property.archived.is_(False),
    ).all()
    surfaces: dict[int, float] = {}
    costs: dict[int, float] = {}
    for item in properties:
        surfaces[item.organization_id] = surfaces.get(item.organization_id, 0) + (item.surface_m2 or 0)
    for item in expenses:
        costs[item.organization_id] = costs.get(item.organization_id, 0) + float(item.amount)
    values = sorted(round(costs[organization_id] / surface, 2) for organization_id, surface in surfaces.items()
                    if surface > 0 and organization_id in costs)
    current_property_ids = {
        item.id for item in properties
        if item.organization_id == context.organization_id
        and (context.site_id is None or item.site_id == context.site_id)
    }
    current_surface = sum(
        item.surface_m2 or 0 for item in properties if item.id in current_property_ids
    )
    current_cost = sum(
        float(item.amount) for item in expenses if item.property_id in current_property_ids
    )
    organization_value = round(current_cost / current_surface, 2) if current_surface else None
    if len(values) < 5:
        return BenchmarkResponse(
            available=False,
            reason="Benchmark masqué tant que cinq organisations comparables ne sont pas disponibles.",
            brand=brand,
            sample_size=len(values),
            organization_cost_per_m2=organization_value,
        )
    median = values[len(values) // 2]
    return BenchmarkResponse(
        available=True,
        brand=brand,
        sample_size=len(values),
        median_cost_per_m2=median,
        organization_cost_per_m2=organization_value,
    )


