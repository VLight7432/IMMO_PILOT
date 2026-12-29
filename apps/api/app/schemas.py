from datetime import date, datetime
from decimal import Decimal
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

BRANDS = {"PUBLIC", "BUSINESS", "HOME", "AGENCY"}

class PropertyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    brand: str = "BUSINESS"
    site_id: int | None = None
    property_type: str = "Bureau"
    address: str = ""
    city: str = ""
    country: str = "FR"
    postal_code: str = ""
    surface_unit: str = "m2"
    surface_m2: float = Field(default=0, ge=0)
    status: str = "occupied"
    ownership_mode: str = "owned"
    acquisition_date: date | None = None
    estimated_value: Decimal | None = Field(default=None, ge=0)
    construction_year: int | None = Field(default=None, ge=1800, le=2200)
    occupant_count: int | None = Field(default=None, ge=0)
    notes: str = ""
    archived: bool = False


class PropertyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    brand: str | None = None
    site_id: int | None = None
    property_type: str | None = None
    address: str | None = None
    city: str | None = None
    country: str | None = None
    postal_code: str | None = None
    surface_unit: str | None = None
    surface_m2: float | None = Field(default=None, ge=0)
    status: str | None = None
    ownership_mode: str | None = None
    acquisition_date: date | None = None
    estimated_value: Decimal | None = Field(default=None, ge=0)
    construction_year: int | None = Field(default=None, ge=1800, le=2200)
    occupant_count: int | None = Field(default=None, ge=0)
    notes: str | None = None
    archived: bool | None = None


class PropertyRead(PropertyCreate):
    id: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

class PropertyCompletenessStage(BaseModel):
    status: Literal["complete", "incomplete"]
    complete: bool
    score: float
    missing_fields: list[str]

class PropertyCompletenessRead(BaseModel):
    score: float
    missing_fields: list[str]
    stages: dict[str, PropertyCompletenessStage]

class ExpenseCreate(BaseModel):
    property_id: int
    category: str = Field(min_length=1, max_length=80)
    description: str = ""
    supplier: str = ""
    amount_excl_tax: Decimal | None = Field(default=None, gt=0)
    amount: Decimal = Field(gt=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    expense_date: date = date.today()
    payment_date: date | None = None
    period_start: date | None = None
    period_end: date | None = None
    status: Literal["planned", "estimated", "paid", "overdue", "cancelled"] = "paid"
    recurring: bool = False
    estimated: bool = False
    capital_component: Decimal | None = Field(default=None, ge=0)
    interest_component: Decimal | None = Field(default=None, ge=0)

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_dates_and_amounts(self):
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValueError("period_end must not be before period_start")
        if self.payment_date and self.payment_date < self.expense_date:
            raise ValueError("payment_date must not be before expense_date")
        if self.amount_excl_tax is not None and self.amount_excl_tax > self.amount:
            raise ValueError("amount_excl_tax must not be greater than amount")
        return self

class ExpenseRead(ExpenseCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)

class ExpenseUpdate(BaseModel):
    category: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = None
    supplier: str | None = None
    amount_excl_tax: Decimal | None = Field(default=None, gt=0)
    amount: Decimal | None = Field(default=None, gt=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    expense_date: date | None = None
    payment_date: date | None = None
    period_start: date | None = None
    period_end: date | None = None
    status: Literal["planned", "estimated", "paid", "overdue", "cancelled"] | None = None
    recurring: bool | None = None
    estimated: bool | None = None
    capital_component: Decimal | None = Field(default=None, ge=0)
    interest_component: Decimal | None = Field(default=None, ge=0)

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        return value.upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_dates_and_amounts(self):
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValueError("period_end must not be before period_start")
        if self.payment_date and self.expense_date and self.payment_date < self.expense_date:
            raise ValueError("payment_date must not be before expense_date")
        if self.amount_excl_tax is not None and self.amount is not None and self.amount_excl_tax > self.amount:
            raise ValueError("amount_excl_tax must not be greater than amount")
        return self

class DashboardSummary(BaseModel):
    property_count: int
    total_surface_m2: float
    total_expenses: float
    currency: str
    average_cost_per_m2: float
    occupied_property_count: int = 0
    vacant_property_count: int = 0
    upcoming_contract_count: int = 0
    expense_count: int = 0
    excluded_currency_count: int = 0
    period_start: date | None = None
    period_end: date | None = None
    monthly_average: float = 0
    total_occupants: int = 0
    occupancy_rate: float = 0
    average_cost_per_occupant: float = 0
    site_id: int | None = None
    category: str | None = None


class SiteDashboardRow(BaseModel):
    site_id: int | None
    site_name: str
    property_count: int
    total_surface_m2: float
    total_expenses: float
    total_occupants: int
    cost_per_m2: float
    cost_per_occupant: float


class EnergySummary(BaseModel):
    energy_type: str
    unit: str
    total_consumption: float
    total_cost: float
    currency: str


class ForecastPoint(BaseModel):
    month: str
    amount: float


class ExpenseForecast(BaseModel):
    brand: str
    currency: str
    method: str
    historical_months: int
    baseline_monthly: float
    points: list[ForecastPoint]


class InsuranceOffer(BaseModel):
    provider: str = Field(min_length=1, max_length=120)
    annual_premium: float = Field(ge=0)
    deductible: float = Field(default=0, ge=0)
    expected_claims: float = Field(default=0, ge=0, le=10)
    coverage_score: float = Field(default=0, ge=0, le=100)


class InsuranceComparison(BaseModel):
    provider: str
    annual_premium: float
    expected_claim_cost: float
    first_year_cost: float
    coverage_score: float


class EnergyOffer(BaseModel):
    provider: str = Field(min_length=1, max_length=120)
    annual_cost: float = Field(ge=0)
    setup_cost: float = Field(default=0, ge=0)
    renewable_score: float = Field(default=0, ge=0, le=100)


class EnergyComparison(BaseModel):
    provider: str
    annual_cost: float
    setup_cost: float
    first_year_cost: float
    renewable_score: float


class BenchmarkResponse(BaseModel):
    available: bool
    reason: str | None = None
    brand: str
    sample_size: int
    median_cost_per_m2: float | None = None
    organization_cost_per_m2: float | None = None


class ExecutiveReport(BaseModel):
    brand: str
    currency: str
    property_count: int
    total_surface_m2: float
    total_expenses: float
    occupancy_rate: float
    energy_cost: float
    open_maintenance_count: int
    pending_recommendation_count: int
    potential_savings: float

class ContractCreate(BaseModel):
    property_id: int
    contract_type: str = Field(min_length=1, max_length=60)
    supplier: str = ""
    reference: str = ""
    start_date: date = date.today()
    end_date: date | None = None
    amount: Decimal = Field(default=Decimal("0"), ge=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    payment_frequency: Literal["monthly", "quarterly", "annual", "one_off"] = "monthly"
    notice_days: int = Field(default=30, ge=0)
    status: Literal["draft", "active", "suspended", "terminated", "expired"] = "active"
    notes: str = ""

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self

class ContractRead(ContractCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)

class ContractUpdate(BaseModel):
    contract_type: str | None = Field(default=None, min_length=1, max_length=60)
    supplier: str | None = None
    reference: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    payment_frequency: Literal["monthly", "quarterly", "annual", "one_off"] | None = None
    notice_days: int | None = Field(default=None, ge=0)
    status: Literal["draft", "active", "suspended", "terminated", "expired"] | None = None
    notes: str | None = None

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        return value.upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self
class RecommendationRead(BaseModel):
    id: int
    property_id: int | None
    brand: str
    title: str
    description: str
    rule: str
    potential_saving: float
    confidence: str
    status: str
    generated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class RecommendationStatusUpdate(BaseModel):
    status: str = Field(pattern="^(new|under_review|approved|rejected|implemented)$")

class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=160)
    organization_name: str = Field(default="", max_length=180)
    brand: str = "BUSINESS"

class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    mfa_code: str | None = Field(default=None, min_length=6, max_length=6)


class MfaSetupRead(BaseModel):
    secret: str
    otpauth_uri: str


class MfaStatusRead(BaseModel):
    enabled: bool


class MfaDisableRequest(BaseModel):
    password: str | None = Field(default=None, min_length=1, max_length=128)
    code: str | None = Field(default=None, min_length=6, max_length=6)

class UserRead(BaseModel):
    id: int
    email: str
    full_name: str
    is_active: bool
    model_config = ConfigDict(from_attributes=True)

class TokenRead(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead

class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    brand: str = "BUSINESS"

class OrganizationRead(BaseModel):
    id: int
    name: str
    brand: str
    model_config = ConfigDict(from_attributes=True)

class MembershipRead(BaseModel):
    id: int
    user_id: int
    organization_id: int
    site_id: int | None
    role: str
    is_active: bool
    permissions: list[str] = []
    model_config = ConfigDict(from_attributes=True)

    @field_validator("permissions", mode="before")
    @classmethod
    def parse_permissions(cls, value):
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                return []
            return parsed if isinstance(parsed, list) else []
        return value or []

class MembershipCreate(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    role: str = "collaborateur"
    site_id: int | None = None
    permissions: list[str] = []

class MembershipUpdate(BaseModel):
    role: str = Field(min_length=3, max_length=40)
    site_id: int | None = None
    permissions: list[str] = []


class SiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    code: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    site_type: str = Field(default="site", min_length=1, max_length=40)
    parent_id: int | None = None

class SiteRead(SiteCreate):
    id: int
    organization_id: int
    is_active: bool
    model_config = ConfigDict(from_attributes=True)

class SiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    code: str | None = Field(default=None, min_length=1, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    site_type: str | None = Field(default=None, min_length=1, max_length=40)
    parent_id: int | None = None


class ExpenseCategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class ExpenseCategoryRead(ExpenseCategoryCreate):
    id: int
    organization_id: int
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


class BusinessCostCreate(BaseModel):
    activity: str = Field(min_length=1, max_length=120)
    employee_count: int = Field(default=0, ge=0)
    amount: Decimal = Field(gt=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    period_start: date
    period_end: date
    notes: str = ""

    @field_validator("activity", "notes")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_period(self):
        if self.period_end < self.period_start:
            raise ValueError("period_end must not be before period_start")
        return self

class BusinessCostRead(BusinessCostCreate):
    id: int
    organization_id: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

class BusinessCostUpdate(BaseModel):
    activity: str | None = Field(default=None, min_length=1, max_length=120)
    employee_count: int | None = Field(default=None, ge=0)
    amount: Decimal | None = Field(default=None, gt=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    period_start: date | None = None
    period_end: date | None = None
    notes: str | None = None

    @field_validator("activity", "notes")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else value

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_optional_currency(cls, value: str | None) -> str | None:
        return value.upper() if isinstance(value, str) else value


class BusinessCostSummary(BaseModel):
    currency: str
    total_amount: float
    total_employees: int
    cost_per_employee: float


class ExchangeRateCreate(BaseModel):
    base_currency: str = Field(min_length=3, max_length=3)
    quote_currency: str = Field(min_length=3, max_length=3)
    rate: float = Field(gt=0)
    effective_date: date


class ExchangeRateRead(ExchangeRateCreate):
    id: int
    organization_id: int
    model_config = ConfigDict(from_attributes=True)


class ScenarioCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    property_id: int | None = None
    reference_cost: Decimal = Field(ge=0)
    estimated_cost: Decimal = Field(ge=0)
    implementation_cost: Decimal = Field(default=Decimal("0"), ge=0)
    transition_cost: Decimal = Field(default=Decimal("0"), ge=0)
    analysis_months: int = Field(default=12, ge=1, le=240)
    status: str = Field(default="draft", min_length=1, max_length=30)
    notes: str = ""

    @field_validator("name", "status")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class ScenarioRead(ScenarioCreate):
    id: int
    organization_id: int
    created_at: datetime
    updated_at: datetime
    gross_saving: float
    net_saving: float
    payback_months: float | None


class ScenarioCompareRequest(BaseModel):
    scenarios: list[ScenarioCreate] = Field(min_length=1, max_length=20)


class ScenarioComparison(BaseModel):
    name: str
    reference_cost: float
    estimated_cost: float
    implementation_cost: float
    transition_cost: float
    analysis_months: int
    gross_saving: float
    net_saving: float
    payback_months: float | None
    model_config = ConfigDict(from_attributes=True)


class EnergyReadingCreate(BaseModel):
    property_id: int
    energy_type: str = Field(min_length=1, max_length=40)
    consumption: float = Field(ge=0)
    unit: str = Field(min_length=1, max_length=20)
    period_start: date
    period_end: date
    cost: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3)


class EnergyReadingRead(EnergyReadingCreate):
    id: int
    organization_id: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class MaintenanceCreate(BaseModel):
    property_id: int
    assigned_user_id: int | None = None
    title: str = Field(min_length=1, max_length=180)
    description: str = ""
    supplier: str = ""
    priority: str = "normal"
    status: str = "open"
    due_date: date | None = None
    estimated_cost: Decimal = Field(default=Decimal("0"), ge=0)
    actual_cost: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3)


class MaintenanceRead(MaintenanceCreate):
    id: int
    organization_id: int
    completed_at: datetime | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class StakeholderInteractionCreate(BaseModel):
    property_id: int
    stakeholder_type: Literal["owner", "tenant", "insurer", "provider"]
    stakeholder_name: str = Field(min_length=1, max_length=160)
    contact_email: str = Field(default="", max_length=255)
    channel: Literal["email", "phone", "portal", "meeting", "letter"] = "email"
    direction: Literal["inbound", "outbound"] = "outbound"
    subject: str = Field(min_length=1, max_length=180)
    message: str = ""
    status: Literal["open", "waiting", "resolved", "archived"] = "open"
    next_action_date: date | None = None


class StakeholderInteractionRead(StakeholderInteractionCreate):
    id: int
    organization_id: int
    created_by_user_id: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class StakeholderInteractionUpdate(BaseModel):
    status: Literal["open", "waiting", "resolved", "archived"] | None = None
    next_action_date: date | None = None
    message: str | None = None


class RentChargeCreate(BaseModel):
    lease_id: int
    period_start: date
    period_end: date
    due_date: date
    rent_amount: Decimal = Field(gt=0)
    charges_amount: Decimal = Field(default=Decimal("0"), ge=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3)
    status: str = Field(default="due", pattern=r"^(issued|due|partial|paid|overdue|void)$")


class RentChargeRead(RentChargeCreate):
    id: int
    organization_id: int
    total_amount: Decimal
    receipt_number: str | None
    issued_at: datetime
    paid_at: datetime | None
    model_config = ConfigDict(from_attributes=True)


class RentPaymentCreate(BaseModel):
    charge_id: int
    amount: Decimal = Field(gt=0)
    paid_at: datetime
    method: str = Field(default="bank_transfer", max_length=30)
    reference: str = Field(default="", max_length=160)


class RentPaymentRead(RentPaymentCreate):
    id: int
    organization_id: int
    status: str
    model_config = ConfigDict(from_attributes=True)


class BankTransactionCreate(BaseModel):
    account_label: str = Field(default="", max_length=120)
    booking_date: date
    amount: Decimal = Field(gt=0)
    direction: str = Field(default="credit", pattern=r"^(credit|debit)$")
    label: str = Field(default="", max_length=255)
    reference: str = Field(default="", max_length=160)


class BankTransactionRead(BankTransactionCreate):
    id: int
    organization_id: int
    status: str
    matched_charge_id: int | None
    imported_at: datetime
    matched_at: datetime | None
    model_config = ConfigDict(from_attributes=True)


class LoanCreate(BaseModel):
    property_id: int
    lender: str = ""
    name: str = Field(min_length=1, max_length=180)
    principal: Decimal = Field(ge=0)
    outstanding_principal: Decimal = Field(ge=0)
    annual_rate: float = Field(default=0, ge=0)
    monthly_payment: float = Field(default=0, ge=0)
    next_payment_date: date | None = None
    end_date: date | None = None
    currency: str = Field(default="EUR", min_length=3, max_length=3)
    status: str = "active"


class LoanRead(LoanCreate):
    id: int
    organization_id: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class LeaseCreate(BaseModel):
    property_id: int
    tenant_name: str = Field(min_length=1, max_length=160)
    tenant_email: str = ""
    monthly_rent: Decimal = Field(gt=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    start_date: date
    end_date: date | None = None
    status: Literal["draft", "active", "ended", "terminated"] = "active"

    @field_validator("tenant_name", "tenant_email")
    @classmethod
    def normalize_lease_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_lease_currency(cls, value: str) -> str:
        return value.upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_lease_dates(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self

class LeaseRead(LeaseCreate):
    id: int
    organization_id: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

class LeaseUpdate(BaseModel):
    tenant_name: str | None = Field(default=None, min_length=1, max_length=160)
    tenant_email: str | None = None
    monthly_rent: Decimal | None = Field(default=None, gt=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    start_date: date | None = None
    end_date: date | None = None
    status: Literal["draft", "active", "ended", "terminated"] | None = None

    @field_validator("tenant_name", "tenant_email")
    @classmethod
    def normalize_optional_lease_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else value

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_optional_lease_currency(cls, value: str | None) -> str | None:
        return value.upper() if isinstance(value, str) else value


ServiceRequestCategory = Literal["maintenance", "plumbing", "electrical", "heating", "water_damage", "access", "other"]
ServiceRequestPriority = Literal["low", "normal", "high", "urgent"]
ServiceRequestStatus = Literal["open", "in_progress", "resolved", "closed"]


class ServiceRequestCreate(BaseModel):
    property_id: int
    lease_id: int | None = None
    title: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=5000)
    category: ServiceRequestCategory
    priority: ServiceRequestPriority = "normal"


class ServiceRequestRead(ServiceRequestCreate):
    id: int
    lease_id: int
    organization_id: int
    requester_user_id: int
    status: ServiceRequestStatus
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ServiceRequestUpdate(BaseModel):
    category: ServiceRequestCategory | None = None
    priority: ServiceRequestPriority | None = None
    status: ServiceRequestStatus | None = None
    title: str | None = Field(default=None, min_length=1, max_length=180)
    description: str | None = Field(default=None, max_length=5000)


class HomeBudgetSummary(BaseModel):
    monthly_expenses: float
    annual_expenses: float
    monthly_debt_service: float
    monthly_interest_cost: float
    monthly_principal_repayment: float
    outstanding_principal: float
    currency: str


class AssistantResponse(BaseModel):
    answer: str
    sources: list[str]
    missing_data: list[str]

class AlertRead(BaseModel):
    kind: str
    title: str
    severity: str
    property_id: int | None = None
    contract_id: int | None = None
    due_date: date | None = None
    message: str


class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=20, max_length=128)
    password: str = Field(min_length=8, max_length=128)


class PasswordResetResponse(BaseModel):
    message: str
    reset_token: str | None = None


class DocumentRead(BaseModel):
    id: int
    organization_id: int
    property_id: int | None
    contract_id: int | None
    filename: str
    content_type: str
    size_bytes: int
    uploaded_by: int
    retention_until: date | None
    deleted_at: datetime | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PropertyDossierRead(BaseModel):
    property: PropertyRead
    completeness: PropertyCompletenessRead
    contracts: list[ContractRead]
    documents: list[DocumentRead]
    expenses: list[ExpenseRead]
    maintenance: list[MaintenanceRead]


class AuditLogRead(BaseModel):
    id: int
    organization_id: int | None
    user_id: int | None
    action: str
    resource_type: str
    resource_id: int | None
    details: dict
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

    @field_validator("details", mode="before")
    @classmethod
    def parse_details(cls, value):
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                return {}
            return parsed if isinstance(parsed, dict) else {}
        return value or {}


class DomainEventRead(BaseModel):
    id: int
    organization_id: int
    actor_user_id: int | None
    event_type: str
    aggregate_type: str
    aggregate_id: int | None
    payload: dict
    correlation_id: str | None
    occurred_at: datetime
    model_config = ConfigDict(from_attributes=True)

    @field_validator("payload", mode="before")
    @classmethod
    def parse_payload(cls, value):
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                return {}
            return parsed if isinstance(parsed, dict) else {}
        return value or {}


class SubscriptionRead(BaseModel):
    id: int
    organization_id: int
    product: str
    plan: str
    status: str
    current_period_end: date | None
    model_config = ConfigDict(from_attributes=True)


class AccountingConnectorUpdate(BaseModel):
    provider: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    status: str = Field(default="configured", pattern=r"^(disabled|configured|error)$")
    configuration: dict[str, object] = Field(default_factory=dict)

    @field_validator("configuration")
    @classmethod
    def reject_secrets(cls, value: dict[str, object]) -> dict[str, object]:
        forbidden = {"secret", "password", "token", "api_key", "apikey", "credential"}
        if any(any(part in forbidden for part in key.lower().replace("-", "_").split("_")) for key in value):
            raise ValueError("Les secrets doivent rester dans un gestionnaire de secrets.")
        return value


class AccountingConnectorRead(BaseModel):
    id: int
    organization_id: int
    provider: str
    status: str
    configuration: dict[str, object]
    last_sync_at: datetime | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AccountingDryRunRequest(BaseModel):
    provider: str | None = Field(default=None, min_length=1, max_length=80)
    since: date | None = None
    until: date | None = None


class AccountingDryRunResponse(BaseModel):
    code: str
    message: str
    provider: str
    dry_run: bool = True


class AgencyContactCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=160)
    email: str = ""
    phone: str = ""
    contact_type: str = Field(default="prospect", max_length=40)
    status: str = Field(default="active", max_length=30)
    source: str = ""
    notes: str = ""


class AgencyContactRead(AgencyContactCreate):
    id: int
    organization_id: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AgencyOpportunityCreate(BaseModel):
    contact_id: int | None = None
    property_id: int | None = None
    title: str = Field(min_length=1, max_length=180)
    stage: str = Field(default="lead", max_length=40)
    amount: Decimal | None = Field(default=None, ge=0)
    probability: int = Field(default=0, ge=0, le=100)
    expected_close: date | None = None
    notes: str = ""


class AgencyOpportunityRead(AgencyOpportunityCreate):
    id: int
    organization_id: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AgencyMandateCreate(BaseModel):
    property_id: int
    contact_id: int | None = None
    mandate_type: str = Field(default="simple", max_length=40)
    status: str = Field(default="draft", max_length=30)
    reference: str = Field(default="", max_length=100)
    start_date: date | None = None
    end_date: date | None = None
    fee_percent: float | None = Field(default=None, ge=0, le=100)
    fixed_fee: Decimal | None = Field(default=None, ge=0)
    notes: str = ""


class AgencyMandateRead(AgencyMandateCreate):
    id: int
    organization_id: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AgencyComplianceCheckCreate(BaseModel):
    mandate_id: int
    check_type: str = Field(min_length=2, max_length=60)
    status: str = Field(default="pending", pattern=r"^(pending|completed|waived)$")
    due_date: date | None = None
    notes: str = ""


class AgencyComplianceCheckRead(AgencyComplianceCheckCreate):
    id: int
    organization_id: int
    completed_at: datetime | None
    completed_by: int | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AgencyComparableCreate(BaseModel):
    property_id: int
    source: str = Field(default="", max_length=120)
    address: str = Field(default="", max_length=255)
    city: str = Field(default="", max_length=100)
    surface_m2: float = Field(gt=0)
    sale_price: Decimal = Field(gt=0)
    transaction_date: date | None = None
    condition: str = Field(default="unknown", max_length=40)
    notes: str = ""


class AgencyComparableRead(AgencyComparableCreate):
    id: int
    organization_id: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AgencyEstimateCreate(BaseModel):
    property_id: int
    adjustment_percent: float = Field(default=0, ge=-50, le=50)
    notes: str = ""


class AgencyEstimateRead(BaseModel):
    id: int
    organization_id: int
    property_id: int
    method: str
    low_value: float
    central_value: float
    high_value: float
    price_m2: float
    comparable_count: int
    confidence: str
    assumptions: dict
    created_by: int | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

    @field_validator("assumptions", mode="before")
    @classmethod
    def parse_assumptions(cls, value):
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                return {}
            return parsed if isinstance(parsed, dict) else {}
        return value or {}


class AgencyAppointmentCreate(BaseModel):
    property_id: int | None = None
    contact_id: int | None = None
    opportunity_id: int | None = None
    mandate_id: int | None = None
    title: str = Field(min_length=1, max_length=180)
    appointment_type: str = Field(default="visit", max_length=40)
    status: str = Field(default="scheduled", pattern=r"^(scheduled|confirmed|completed|cancelled|no_show)$")
    starts_at: datetime
    ends_at: datetime
    location: str = Field(default="", max_length=255)
    notes: str = ""
    outcome: str = ""


class AgencyAppointmentRead(AgencyAppointmentCreate):
    id: int
    organization_id: int
    created_by: int | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AgencySignatureRecipientCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=3, max_length=255)
    role: str = Field(default="signatory", max_length=40)
    signing_order: int = Field(default=1, ge=1)


class AgencySignatureRecipientRead(AgencySignatureRecipientCreate):
    id: int
    envelope_id: int
    status: str
    signed_at: datetime | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AgencySignatureEnvelopeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    mandate_id: int | None = None
    opportunity_id: int | None = None
    document_id: int | None = None
    provider: str = Field(default="manual", pattern=r"^[a-z0-9][a-z0-9._-]*$", max_length=40)
    expires_at: datetime | None = None
    recipients: list[AgencySignatureRecipientCreate] = Field(min_length=1, max_length=20)


class AgencySignatureEnvelopeRead(BaseModel):
    id: int
    organization_id: int
    mandate_id: int | None
    opportunity_id: int | None
    document_id: int | None
    title: str
    provider: str
    provider_envelope_id: str | None
    status: str
    expires_at: datetime | None
    sent_at: datetime | None
    completed_at: datetime | None
    created_by: int | None
    created_at: datetime
    updated_at: datetime
    recipients: list[AgencySignatureRecipientRead] = []
    model_config = ConfigDict(from_attributes=True)


class AgencyListingCreate(BaseModel):
    property_id: int
    mandate_id: int | None = None
    title: str = Field(min_length=1, max_length=180)
    description: str = ""
    asking_price: Decimal | None = Field(default=None, ge=0)
    status: str = Field(default="draft", pattern=r"^(draft|published|paused|withdrawn)$")


class AgencyListingPublicationCreate(BaseModel):
    portal: str = Field(min_length=2, max_length=60, pattern=r"^[a-z0-9._-]+$")


class AgencyListingPublicationRead(AgencyListingPublicationCreate):
    id: int
    listing_id: int
    status: str
    external_id: str | None
    attempts: int
    last_error: str
    published_at: datetime | None
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AgencyListingRead(AgencyListingCreate):
    id: int
    organization_id: int
    created_by: int | None
    created_at: datetime
    updated_at: datetime
    publications: list[AgencyListingPublicationRead] = []
    model_config = ConfigDict(from_attributes=True)


class AgencyLeadSequenceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    channel: str = Field(default="task", pattern=r"^(task|email|sms)$")
    steps: list[dict[str, object]] = Field(min_length=1, max_length=20)
    is_active: bool = True


class AgencyLeadSequenceRead(BaseModel):
    id: int
    organization_id: int
    name: str
    channel: str
    steps: list[dict[str, object]]
    is_active: bool
    created_by: int | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)

    @field_validator("steps", mode="before")
    @classmethod
    def parse_steps(cls, value):
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                return []
            return parsed if isinstance(parsed, list) else []
        return value or []


class AgencyLeadEnrollmentCreate(BaseModel):
    sequence_id: int
    contact_id: int
    opportunity_id: int | None = None


class AgencyLeadEnrollmentRead(BaseModel):
    id: int
    organization_id: int
    sequence_id: int
    contact_id: int
    opportunity_id: int | None
    status: str
    current_step: int
    next_action_at: datetime | None
    last_action_at: datetime | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AgencyTaskCreate(BaseModel):
    contact_id: int | None = None
    opportunity_id: int | None = None
    mandate_id: int | None = None
    title: str = Field(min_length=1, max_length=180)
    task_type: str = Field(default="follow_up", max_length=40)
    status: str = Field(default="open", max_length=30)
    priority: str = Field(default="normal", max_length=20)
    due_date: date | None = None
    notes: str = ""


class AgencyTaskRead(AgencyTaskCreate):
    id: int
    organization_id: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class SubscriptionUpdate(BaseModel):
    plan: str = Field(min_length=2, max_length=40)
