import csv
import io

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Expense, Lease, Property, RentCharge, RentPayment
from ..audit import record_audit
from ..schemas import BRANDS
from ..tenancy import TenantContext, get_tenant_context, site_scope

router = APIRouter(prefix="/api/v1/exports", tags=["exports"])


def _dataset(resource: str, brand: str, context: TenantContext, db: Session) -> tuple[list[str], list[list]]:
    organization_id = context.organization_id
    if resource == "properties":
        items = db.query(Property).filter(
            Property.brand == brand,
            Property.organization_id == organization_id,
            Property.archived.is_(False),
            site_scope(context, Property.site_id),
        ).all()
        return ["id", "name", "brand", "property_type", "address", "city", "country", "surface_m2", "status"], [
            [p.id, p.name, p.brand, p.property_type, p.address, p.city, p.country, p.surface_m2, p.status]
            for p in items
        ]
    if resource == "rent-charges":
        items = db.query(RentCharge, Lease, Property).join(
            Lease, Lease.id == RentCharge.lease_id,
        ).join(Property, Property.id == Lease.property_id).filter(
            RentCharge.organization_id == organization_id,
            Property.organization_id == organization_id,
            Property.brand == brand,
            Property.archived.is_(False),
            site_scope(context, Property.site_id),
            RentCharge.status != "void",
        ).order_by(RentCharge.period_start.desc()).all()
        return ["id", "lease_id", "property_id", "property_name", "tenant_name", "period_start", "period_end", "due_date", "rent_amount", "charges_amount", "total_amount", "currency", "status"], [
            [charge.id, lease.id, property_item.id, property_item.name, lease.tenant_name,
             charge.period_start, charge.period_end, charge.due_date, charge.rent_amount,
             charge.charges_amount, charge.total_amount, charge.currency, charge.status]
            for charge, lease, property_item in items
        ]
    if resource == "rent-payments":
        items = db.query(RentPayment, RentCharge, Lease, Property).join(
            RentCharge, RentCharge.id == RentPayment.charge_id,
        ).join(Lease, Lease.id == RentCharge.lease_id).join(
            Property, Property.id == Lease.property_id,
        ).filter(
            RentPayment.organization_id == organization_id,
            Property.organization_id == organization_id,
            Property.brand == brand,
            Property.archived.is_(False),
            site_scope(context, Property.site_id),
            RentPayment.status == "confirmed",
        ).order_by(RentPayment.paid_at.desc()).all()
        return ["id", "charge_id", "lease_id", "property_id", "property_name", "tenant_name", "amount", "paid_at", "method", "reference"], [
            [payment.id, charge.id, lease.id, property_item.id, property_item.name,
             lease.tenant_name, payment.amount, payment.paid_at, payment.method, payment.reference]
            for payment, charge, lease, property_item in items
        ]
    items = db.query(Expense).join(Property).filter(
        Expense.organization_id == organization_id,
        Property.brand == brand,
        Property.archived.is_(False),
        site_scope(context, Property.site_id),
    ).all()
    return ["id", "property_id", "category", "supplier", "amount", "currency", "expense_date", "status", "recurring"], [
        [e.id, e.property_id, e.category, e.supplier, e.amount, e.currency, e.expense_date, e.status, e.recurring]
        for e in items
    ]


@router.get("/{resource}.{extension}")
def export_resource(
    resource: str,
    extension: str,
    brand: str = Query(default="BUSINESS"),
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    if resource not in {"properties", "expenses", "rent-charges", "rent-payments"} or extension not in {"csv", "xlsx", "pdf"}:
        from fastapi import HTTPException
        raise HTTPException(404, "Export demandé inconnu.")
    brand = brand.upper()
    if brand not in BRANDS:
        from fastapi import HTTPException
        raise HTTPException(400, "Marque inconnue.")
    headers, rows = _dataset(resource, brand, context, db)
    record_audit(db, context, "export", resource, details={"extension": extension, "brand": brand})
    db.commit()
    if extension == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows(rows)
        content = output.getvalue().encode("utf-8")
        media_type = "text/csv; charset=utf-8"
    elif extension == "xlsx":
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
        output = io.BytesIO()
        workbook.save(output)
        content = output.getvalue()
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        output = io.BytesIO()
        canvas = Canvas(output, pagesize=A4)
        width, height = A4
        canvas.setTitle(f"{resource}-{brand.lower()}")
        canvas.setFont("Helvetica-Bold", 14)
        canvas.drawString(40, height - 45, f"IMMO-PILOT - {resource.title()} ({brand})")
        canvas.setFont("Helvetica", 8)
        y = height - 70
        for value in headers:
            canvas.drawString(40 + (headers.index(value) % 4) * 130, y, value[:20])
        y -= 18
        for row in rows:
            for index, value in enumerate(row[:4]):
                canvas.drawString(40 + index * 130, y, str(value)[:20])
            y -= 14
            if y < 45:
                canvas.showPage()
                y = height - 45
        canvas.save()
        content = output.getvalue()
        media_type = "application/pdf"
    return StreamingResponse(
        iter([content]),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{resource}-{brand.lower()}.{extension}"'},
    )
