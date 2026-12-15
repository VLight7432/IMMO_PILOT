from fastapi import APIRouter, Depends, HTTPException, Query
from decimal import Decimal
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Expense, Property, Scenario
from ..schemas import AssistantResponse, ScenarioCompareRequest, ScenarioComparison, ScenarioCreate, ScenarioRead
from ..tenancy import TenantContext, get_tenant_context, require_roles, site_scope

router = APIRouter(prefix="/api/v1", tags=["scenarios"])


def _comparison(payload: ScenarioCreate) -> ScenarioComparison:
    annual_gross = max(payload.reference_cost - payload.estimated_cost, Decimal("0"))
    gross = annual_gross * payload.analysis_months / Decimal("12")
    net = gross - payload.implementation_cost - payload.transition_cost
    payback = (
        None if annual_gross <= 0
        else (payload.implementation_cost + payload.transition_cost) / annual_gross * Decimal("12")
    )
    return ScenarioComparison(
        name=payload.name,
        reference_cost=payload.reference_cost,
        estimated_cost=payload.estimated_cost,
        implementation_cost=payload.implementation_cost,
        transition_cost=payload.transition_cost,
        analysis_months=payload.analysis_months,
        gross_saving=gross,
        net_saving=net,
        payback_months=payback,
    )


def _read(item: Scenario) -> ScenarioRead:
    annual_gross = max(item.reference_cost - item.estimated_cost, Decimal("0"))
    gross = annual_gross * item.analysis_months / Decimal("12")
    net = gross - item.implementation_cost - item.transition_cost
    payback = None if annual_gross <= 0 else (item.implementation_cost + item.transition_cost) / annual_gross * Decimal("12")
    return ScenarioRead(
        **{key: getattr(item, key) for key in (
            "id", "organization_id", "name", "property_id", "reference_cost", "estimated_cost",
            "implementation_cost", "transition_cost", "analysis_months", "status", "notes",
            "created_at", "updated_at",
        )},
        gross_saving=gross,
        net_saving=net,
        payback_months=payback,
    )


@router.get("/scenarios", response_model=list[ScenarioRead])
def list_scenarios(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    return [_read(item) for item in db.query(Scenario).outerjoin(
        Property, Scenario.property_id == Property.id
    ).filter(
        Scenario.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).order_by(Scenario.created_at.desc()).offset(offset).limit(limit).all()]


@router.post("/scenarios", response_model=ScenarioRead, status_code=201)
def create_scenario(
    payload: ScenarioCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire", "analyste")),
    db: Session = Depends(get_db),
):
    if payload.property_id and not db.query(Property).filter(
        Property.id == payload.property_id,
        Property.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).first():
        raise HTTPException(404, "Bien immobilier introuvable.")
    item = Scenario(**payload.model_dump(), organization_id=context.organization_id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return _read(item)


@router.post("/scenarios/compare", response_model=list[ScenarioComparison])
def compare_scenarios(
    payload: ScenarioCompareRequest,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire", "analyste")),
    db: Session = Depends(get_db),
):
    for scenario in payload.scenarios:
        if scenario.property_id and not db.query(Property).filter(
            Property.id == scenario.property_id,
            Property.organization_id == context.organization_id,
            site_scope(context, Property.site_id),
        ).first():
            raise HTTPException(404, "Bien immobilier introuvable.")
    return sorted(
        (_comparison(scenario) for scenario in payload.scenarios),
        key=lambda item: item.net_saving,
        reverse=True,
    )


@router.patch("/scenarios/{scenario_id}", response_model=ScenarioRead)
def update_scenario(
    scenario_id: int,
    payload: ScenarioCreate,
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    item = db.query(Scenario).outerjoin(Property, Scenario.property_id == Property.id).filter(
        Scenario.id == scenario_id, Scenario.organization_id == context.organization_id
        ,site_scope(context, Property.site_id)
    ).first()
    if not item:
        raise HTTPException(404, "Scénario introuvable.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return _read(item)


@router.get("/assistant", response_model=AssistantResponse)
def assistant(
    question: str,
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    expenses = db.query(Expense).join(Property).filter(
        Expense.organization_id == context.organization_id,
        site_scope(context, Property.site_id),
    ).all()
    total = sum(item.amount for item in expenses if item.currency == "EUR")
    categories: dict[str, float] = {}
    for item in expenses:
        if item.currency == "EUR":
            categories[item.category] = categories.get(item.category, 0) + item.amount
    top = max(categories, key=categories.get) if categories else None
    sources = [f"{len(expenses)} dépense(s) enregistrée(s)", "Montants EUR uniquement"]
    missing = [] if expenses else ["dépenses"]
    if top:
        answer = f"Les dépenses analysées représentent {total:.2f} EUR. Le poste principal est « {top} » avec {categories[top]:.2f} EUR."
    else:
        answer = "Aucune dépense en EUR ne permet encore de répondre précisément à cette question."
    return AssistantResponse(answer=answer, sources=sources, missing_data=missing)
