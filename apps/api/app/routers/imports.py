import csv
import io
from zipfile import BadZipFile
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy.orm import Session

from ..database import get_db
from ..config import settings
from ..models import Expense, Property
from ..ocr import OCRAdapterError, get_ocr_adapter
from ..audit import record_audit
from ..ocr import OCRAdapterError, get_ocr_adapter
from ..tenancy import TenantContext, require_roles, site_scope

router = APIRouter(prefix="/api/v1/imports", tags=["imports"])


def _rows_from_text(text: str) -> list[dict[str, str]]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return []
    delimiter = ";" if ";" in lines[0] else ","
    if delimiter in lines[0]:
        return list(csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delimiter))
    row: dict[str, str] = {}
    for line in lines:
        if ":" in line:
            key, value = line.split(":", 1)
            row[key.strip()] = value.strip()
    return [row] if row else []


def _rows(filename: str, content: bytes) -> list[dict[str, str]]:
    if filename.lower().endswith(".csv"):
        return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    if filename.lower().endswith(".xlsx"):
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = workbook.active
        values = list(sheet.values)
        if not values:
            return []
        headers = [str(value or "").strip() for value in values[0]]
        return [dict(zip(headers, row)) for row in values[1:]]
    if filename.lower().endswith(".pdf"):
        reader = PdfReader(io.BytesIO(content))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        rows = _rows_from_text(text)
        if rows:
            return rows
        adapter = get_ocr_adapter(settings.ocr_adapter)
        if adapter is None:
            return []
        try:
            return _rows_from_text(adapter.extract_text(content, filename))
        except OCRAdapterError as error:
            raise HTTPException(503, "Le service OCR local est indisponible.") from error
    raise HTTPException(400, "Format non supporté. Utilisez CSV ou XLSX.")


def _rows_from_text(text: str) -> list[dict[str, str]]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return []
    delimiter = ";" if ";" in lines[0] else ","
    if delimiter in lines[0]:
        return list(csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delimiter))
    row: dict[str, str] = {}
    for line in lines:
        if ":" in line:
            key, value = line.split(":", 1)
            row[key.strip()] = value.strip()
    return [row] if row else []


def _text(row: dict, key: str, default: str = "") -> str:
    value = row.get(key, default)
    return str(value).strip() if value is not None else default


def _text_any(row: dict, keys: tuple[str, ...], default: str = "") -> str:
    normalized = {str(key).strip().lower(): value for key, value in row.items()}
    for key in keys:
        value = normalized.get(key.lower())
        if value is not None and str(value).strip():
            return str(value).strip()
    return default


def _number_any(row: dict, keys: tuple[str, ...]) -> float:
    value = _text_any(row, keys)
    normalized = value.replace(" ", "")
    if "," in normalized and "." not in normalized:
        normalized = normalized.replace(",", ".")
    return float(normalized)


@router.post("/{resource}")
async def import_resource(
    resource: str,
    file: UploadFile = File(...),
    preview: bool = Query(default=False),
    context: TenantContext = Depends(require_roles("administrateur", "gestionnaire")),
    db: Session = Depends(get_db),
):
    if resource not in {"properties", "expenses"}:
        raise HTTPException(404, "Ressource importable inconnue.")
    content = await file.read()
    if len(content) > settings.max_import_size_bytes:
        raise HTTPException(413, f"Fichier trop volumineux. Limite : {settings.max_import_size_bytes // (1024 * 1024)} Mo.")
    try:
        rows = _rows(file.filename or "", content)
        if (file.filename or "").lower().endswith(".pdf") and not rows:
            adapter = get_ocr_adapter(settings.ocr_adapter, settings.tesseract_executable, settings.ocr_timeout_seconds)
            if adapter:
                try:
                    rows = _rows_from_text(adapter.extract_text(content, file.filename or "document.pdf"))
                except OCRAdapterError as error:
                    raise HTTPException(422, str(error)) from error
    except (BadZipFile, InvalidFileException, PdfReadError, UnicodeDecodeError, ValueError) as error:
        raise HTTPException(400, f"Fichier importable invalide : {error}") from error
    ocr_required = (file.filename or "").lower().endswith(".pdf") and not rows
    imported = 0
    rejected: list[dict] = []
    duplicate_count = 0
    for line_number, row in enumerate(rows, start=2):
        try:
            if resource == "properties":
                name = _text_any(row, ("name", "property_name", "building_name", "asset_name"))
                if not name:
                    raise ValueError("name est obligatoire")
                brand = _text_any(row, ("brand", "product", "portfolio"), "BUSINESS").upper()
                if brand not in {"PUBLIC", "BUSINESS", "HOME", "AGENCY"}:
                    raise ValueError("brand doit être PUBLIC, BUSINESS, HOME ou AGENCY")
                city = _text_any(row, ("city", "town", "commune"))
                duplicate = db.query(Property).filter(
                    Property.name == name,
                    Property.city == city,
                    Property.brand == brand,
                    Property.organization_id == context.organization_id,
                    site_scope(context, Property.site_id),
                ).first()
                if duplicate:
                    duplicate_count += 1
                    raise ValueError("doublon potentiel avec un bien existant")
                db.add(Property(
                    name=name,
                    brand=brand,
                    property_type=_text_any(row, ("property_type", "asset_type", "building_type"), "Autre"),
                    address=_text_any(row, ("address", "street", "address_line")),
                    city=city,
                    country=_text_any(row, ("country", "country_code"), "FR").upper(),
                    postal_code=_text_any(row, ("postal_code", "postcode", "zip_code")),
                    surface_m2=_number_any(row, ("surface_m2", "surface", "area_m2")) if _text_any(row, ("surface_m2", "surface", "area_m2")) else 0,
                    status=_text_any(row, ("status", "occupancy_status"), "occupied"),
                    organization_id=context.organization_id,
                ))
            else:
                property_id = int(_number_any(row, ("property_id", "building_id", "asset_id")))
                property_item = db.query(Property).filter(
                    Property.id == property_id,
                    Property.organization_id == context.organization_id,
                    site_scope(context, Property.site_id),
                ).first()
                if not property_item:
                    raise ValueError("property_id introuvable")
                amount = _number_any(row, ("amount", "total", "debit", "net_amount"))
                if amount <= 0:
                    raise ValueError("amount doit être positif")
                db.add(Expense(
                    property_id=property_id,
                    category=_text_any(row, ("category", "account", "account_name", "expense_type"), "Autres"),
                    description=_text_any(row, ("description", "label", "memo")),
                    supplier=_text_any(row, ("supplier", "vendor", "provider")),
                    amount=amount,
                    currency=_text_any(row, ("currency", "currency_code"), "EUR").upper(),
                    expense_date=date.fromisoformat(_text_any(row, ("expense_date", "date", "posting_date"), date.today().isoformat())),
                    status=_text_any(row, ("status", "payment_status"), "paid"),
                    recurring=_text_any(row, ("recurring", "recurrent"), "false").lower() in {"1", "true", "yes", "oui"},
                    organization_id=context.organization_id,
                ))
            imported += 1
        except (TypeError, ValueError) as error:
            rejected.append({"line": line_number, "reason": str(error)})
    if preview:
        db.rollback()
    else:
        db.commit()
        record_audit(db, context, "import", resource, details={
            "detected_rows": len(rows),
            "imported_rows": imported,
            "rejected_rows": len(rejected),
        })
        db.commit()
    return {
        "resource": resource,
        "preview": preview,
        "detected_rows": len(rows),
        "imported_rows": imported,
        "rejected_rows": len(rejected),
        "duplicate_potentials": duplicate_count,
        "ocr_required": ocr_required,
        "rejections": rejected,
    }
