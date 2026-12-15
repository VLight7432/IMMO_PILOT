from fastapi import APIRouter, Depends, Query
from datetime import date, timedelta
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Contract, EnergyReading, ExchangeRate, Expense, MaintenanceWorkOrder, Property, Recommendation, Site
from ..schemas import DashboardSummary, EnergySummary, ExecutiveReport, ExpenseForecast, ForecastPoint, SiteDashboardRow, BRANDS
from ..tenancy import TenantContext, get_tenant_context, site_scope

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


def _add_month(value: date, offset: int) -> date:
    month = value.month - 1 + offset
    return date(value.year + month // 12, month % 12 + 1, 1)


def _converted_expenses(expenses: list[Expense], currency: str, db: Session) -> tuple[float, int]:
    total = 0.0
    excluded = 0
    for item in expenses:
        if item.currency == currency:
            total += float(item.amount)
            continue
        rate = db.query(ExchangeRate).filter(
            ExchangeRate.organization_id == item.organization_id,
            ExchangeRate.base_currency == item.currency,
            ExchangeRate.quote_currency == currency,
            ExchangeRate.effective_date <= item.expense_date,
        ).order_by(ExchangeRate.effective_date.desc()).first()
        if rate:
            total += float(item.amount) * float(rate.rate)
        else:
            excluded += 1
    return total, excluded


def _converted_amount(amount: float | None, source_currency: str, target_currency: str, organization_id: int, effective_date: date, db: Session) -> tuple[float, bool]:
    if not amount:
        return 0.0, True
    if source_currency == target_currency:
        return float(amount), True
    rate = db.query(ExchangeRate).filter(
        ExchangeRate.organization_id == organization_id,
        ExchangeRate.base_currency == source_currency,
        ExchangeRate.quote_currency == target_currency,
        ExchangeRate.effective_date <= effective_date,
    ).order_by(ExchangeRate.effective_date.desc()).first()
    if not rate:
        return 0.0, False
    return float(amount) * float(rate.rate), True


@router.get("/executive-report", response_model=ExecutiveReport)
def executive_report(
    brand: str = Query(default="BUSINESS"),
    currency: str = Query(default="EUR", min_length=3, max_length=3),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    brand = brand.upper()
    currency = currency.upper()
    if brand not in BRANDS:
        from fastapi import HTTPException
        raise HTTPException(400, "Marque inconnue.")
    property_filter = (
        Property.organization_id == context.organization_id,
        Property.brand == brand,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    )
    property_metrics = db.query(
        func.count(Property.id),
        func.coalesce(func.sum(Property.surface_m2), 0),
        func.coalesce(func.sum(case((Property.status == "occupied", 1), else_=0)), 0),
    ).filter(*property_filter).one()
    property_count, total_surface, occupied = property_metrics
    property_ids = select(Property.id).where(*property_filter)
    expense_rows = db.query(Expense).filter(
        Expense.organization_id == context.organization_id,
        Expense.property_id.in_(property_ids),
    ).all()
    total_expenses, _ = _converted_expenses(expense_rows, currency, db)
    energy_rows = db.query(EnergyReading).join(Property).filter(
        EnergyReading.organization_id == context.organization_id,
        EnergyReading.property_id.in_(property_ids),
        site_scope(context, Property.site_id),
    ).all()
    energy_cost = sum(
        _converted_amount(
            item.cost, item.currency, currency, context.organization_id,
            item.period_end, db,
        )[0]
        for item in energy_rows
    )
    open_maintenance = db.query(MaintenanceWorkOrder).join(Property).filter(
        MaintenanceWorkOrder.organization_id == context.organization_id,
        MaintenanceWorkOrder.status != "completed",
        MaintenanceWorkOrder.property_id.in_(property_ids),
        site_scope(context, Property.site_id),
    ).count()
    recommendation_metrics = db.query(
        func.count(Recommendation.id),
        func.coalesce(func.sum(Recommendation.potential_saving), 0),
    ).filter(
        Recommendation.organization_id == context.organization_id,
        Recommendation.brand == brand,
        Recommendation.status.in_(("new", "under_review", "approved")),
    ).one()
    recommendation_count, potential_savings = recommendation_metrics
    return ExecutiveReport(
        brand=brand,
        currency=currency,
        property_count=property_count,
        total_surface_m2=float(total_surface or 0),
        total_expenses=round(total_expenses, 2),
        occupancy_rate=round(occupied / property_count * 100, 2) if property_count else 0,
        energy_cost=float(energy_cost),
        open_maintenance_count=open_maintenance,
        pending_recommendation_count=recommendation_count,
        potential_savings=round(float(potential_savings or 0), 2),
    )


@router.get("/energy", response_model=list[EnergySummary])
def energy_summary(
    brand: str = Query(default="BUSINESS"),
    currency: str = Query(default="EUR", min_length=3, max_length=3),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    brand = brand.upper()
    if brand not in BRANDS:
        from fastapi import HTTPException
        raise HTTPException(400, "Marque inconnue.")
    readings = db.query(EnergyReading).join(Property).filter(
        EnergyReading.organization_id == context.organization_id,
        Property.organization_id == context.organization_id,
        Property.brand == brand,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    ).all()
    grouped: dict[tuple[str, str], list[float]] = {}
    for item in readings:
        key = (item.energy_type, item.unit)
        converted, _ = _converted_amount(
            item.cost, item.currency, currency.upper(), context.organization_id,
            item.period_end, db,
        )
        values = grouped.setdefault(key, [0.0, 0.0])
        values[0] += item.consumption or 0
        values[1] += converted
    return [
        EnergySummary(energy_type=energy_type, unit=unit, total_consumption=round(values[0], 2),
                      total_cost=round(values[1], 2), currency=currency.upper())
        for (energy_type, unit), values in grouped.items()
    ]


@router.get("/forecast", response_model=ExpenseForecast)
def expense_forecast(
    brand: str = Query(default="BUSINESS"),
    currency: str = Query(default="EUR", min_length=3, max_length=3),
    horizon_months: int = Query(default=3, ge=1, le=12),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    brand = brand.upper()
    currency = currency.upper()
    if brand not in BRANDS:
        from fastapi import HTTPException
        raise HTTPException(400, "Marque inconnue.")
    property_filter = (
        Property.organization_id == context.organization_id,
        Property.brand == brand,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    )
    property_ids = select(Property.id).where(*property_filter)
    rows = db.query(Expense).filter(
        Expense.organization_id == context.organization_id,
        Expense.property_id.in_(property_ids),
    ).all()
    current_month = date.today().replace(day=1)
    monthly: dict[str, float] = {}
    for row in rows:
        month = row.expense_date.replace(day=1)
        if month < _add_month(current_month, -11) or month > current_month:
            continue
        amount, available = _converted_amount(
            row.amount, row.currency, currency, context.organization_id,
            row.expense_date, db,
        )
        if available:
            key = month.isoformat()
            monthly[key] = monthly.get(key, 0) + amount
    history = [round(monthly.get(_add_month(current_month, offset).isoformat(), 0), 2) for offset in range(-11, 1)]
    populated = [value for value in history if value > 0]
    baseline = sum(populated) / len(populated) if populated else 0
    return ExpenseForecast(
        brand=brand,
        currency=currency,
        method="Moyenne des mois historiques disponibles, sans extrapolation spéculative.",
        historical_months=len(populated),
        baseline_monthly=round(baseline, 2),
        points=[
            ForecastPoint(month=_add_month(current_month, offset).isoformat(), amount=round(baseline, 2))
            for offset in range(1, horizon_months + 1)
        ],
    )


@router.get("/sites", response_model=list[SiteDashboardRow])
def sites_comparison(
    brand: str = Query(default="BUSINESS"),
    currency: str = Query(default="EUR", min_length=3, max_length=3),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    brand = brand.upper()
    if brand not in BRANDS:
        from fastapi import HTTPException
        raise HTTPException(400, "Marque inconnue.")
    property_filter = (
        Property.brand == brand,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    )
    property_rows = db.query(
        Property.site_id,
        func.count(Property.id),
        func.coalesce(func.sum(Property.surface_m2), 0),
        func.coalesce(func.sum(Property.occupant_count), 0),
    ).filter(*property_filter).group_by(Property.site_id).all()
    site_ids = [site_id for site_id, *_ in property_rows if site_id is not None]
    site_names = {
        site_id: name
        for site_id, name in db.query(Site.id, Site.name).filter(
            Site.organization_id == context.organization_id,
            Site.id.in_(site_ids) if site_ids else False,
        ).all()
    }
    expense_query = db.query(Expense, Property.site_id).join(Property).filter(
        Property.brand == brand,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    )
    if start_date:
        expense_query = expense_query.filter(Expense.expense_date >= start_date)
    if end_date:
        expense_query = expense_query.filter(Expense.expense_date <= end_date)
    expense_by_site: dict[int | None, float] = {}
    for item, site_id in expense_query.all():
        converted, _ = _converted_amount(
            item.amount, item.currency, currency.upper(), context.organization_id,
            item.expense_date, db,
        )
        expense_by_site[site_id] = expense_by_site.get(site_id, 0) + converted
    grouped: dict[int | None, dict] = {}
    for site_id, property_count, surface, occupants in property_rows:
        grouped[site_id] = {
            "site_name": site_names.get(site_id, f"Site {site_id}") if site_id else "Sans site",
            "property_count": property_count,
            "total_surface_m2": float(surface or 0),
            "total_expenses": 0.0,
            "total_occupants": occupants,
        }
    for site_id, amount in expense_by_site.items():
        if site_id in grouped:
            grouped[site_id]["total_expenses"] += amount
    return [
        SiteDashboardRow(
            site_id=site_id,
            **row,
            cost_per_m2=round(row["total_expenses"] / row["total_surface_m2"], 2)
            if row["total_surface_m2"] else 0,
            cost_per_occupant=round(row["total_expenses"] / row["total_occupants"], 2)
            if row["total_occupants"] else 0,
        )
        for site_id, row in grouped.items()
    ]

@router.get("/summary", response_model=DashboardSummary)
def summary(
    brand: str = Query(default="BUSINESS"),
    currency: str = Query(default="EUR", min_length=3, max_length=3),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    site_id: int | None = Query(default=None),
    category: str | None = Query(default=None),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    brand = brand.upper()
    if brand not in BRANDS:
        from fastapi import HTTPException
        raise HTTPException(400, "Marque inconnue.")
    property_query = db.query(
        func.count(Property.id), func.coalesce(func.sum(Property.surface_m2), 0)
    ).filter(
        Property.brand == brand,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    )
    if site_id is not None:
        property_query = property_query.filter(Property.site_id == site_id)
    property_count, surface = property_query.one()
    total_occupants = property_query.with_entities(
        func.coalesce(func.sum(Property.occupant_count), 0)
    ).scalar() or 0
    expense_query = db.query(Expense).join(Property).filter(
        Property.brand == brand,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    )
    if start_date:
        expense_query = expense_query.filter(Expense.expense_date >= start_date)
    if end_date:
        expense_query = expense_query.filter(Expense.expense_date <= end_date)
    if site_id is not None:
        expense_query = expense_query.filter(Property.site_id == site_id)
    if category:
        expense_query = expense_query.filter(Expense.category == category)
    currency = currency.upper()
    expense_rows = expense_query.all()
    total, excluded_currency_count = _converted_expenses(expense_rows, currency, db)
    expense_count = expense_query.count()
    occupancy_query = db.query(Property).filter(
        Property.brand == brand,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
        Property.status == "occupied",
    )
    vacant_query = db.query(Property).filter(
        Property.brand == brand,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
        Property.status == "vacant",
    )
    if site_id is not None:
        occupancy_query = occupancy_query.filter(Property.site_id == site_id)
        vacant_query = vacant_query.filter(Property.site_id == site_id)
    occupied = occupancy_query.count()
    vacant = vacant_query.count()
    upcoming_query = db.query(func.count(Contract.id)).join(Property).filter(
        Property.brand == brand,
        Property.organization_id == context.organization_id,
        Property.archived.is_(False),
        Contract.status == "active",
        Contract.end_date.is_not(None),
        Contract.end_date <= date.today() + timedelta(days=90),
    )
    if site_id is not None:
        upcoming_query = upcoming_query.filter(Property.site_id == site_id)
    upcoming = upcoming_query.scalar()
    average = float(total or 0) / float(surface) if surface else 0
    if start_date and end_date:
        months = max(1, (end_date.year - start_date.year) * 12 + end_date.month - start_date.month + 1)
    else:
        months = 12
    return DashboardSummary(
        property_count=property_count,
        total_surface_m2=float(surface or 0),
        total_expenses=round(total, 2),
        currency=currency,
        average_cost_per_m2=round(average, 2),
        occupied_property_count=occupied or 0,
        vacant_property_count=vacant or 0,
        upcoming_contract_count=upcoming or 0,
        expense_count=expense_count,
        excluded_currency_count=excluded_currency_count,
        period_start=start_date,
        period_end=end_date,
        monthly_average=round(total / months, 2),
        total_occupants=int(total_occupants),
        occupancy_rate=round((occupied / property_count) * 100, 2) if property_count else 0,
        average_cost_per_occupant=round(total / total_occupants, 2) if total_occupants else 0,
        site_id=site_id,
        category=category,
    )
