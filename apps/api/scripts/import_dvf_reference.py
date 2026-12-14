#!/usr/bin/env python3
"""Import aggregate DVF public transactions into agency comparables.

The default mode is offline: ``--input`` must point to a file already
downloaded by the operator. ``--source-url`` is an explicit opt-in download
and is recorded for attribution.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import unicodedata
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile, is_zipfile

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import Base, SessionLocal, engine
from app.models import AgencyComparable, Organization, Property

OFFICIAL_DVF_URL = "https://www.data.gouv.fr/fr/datasets/demandes-de-valeurs-foncieres/"
SOURCE_NAME = "DVF public"
DVF_DATE_FORMATS = ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d")
MIN_PLAUSIBLE_PRICE_PER_M2 = 100.0
MAX_PLAUSIBLE_PRICE_PER_M2 = 50_000.0


def _key(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def _first_non_empty_scalar(value: object) -> str:
    if isinstance(value, (list, tuple)):
        for item in value:
            normalized = _first_non_empty_scalar(item)
            if normalized:
                return normalized
        return ""
    if value is None or isinstance(value, (dict, set)):
        return ""
    value = unicodedata.normalize("NFKC", str(value)).replace("\xa0", " ")
    return re.sub(r"\s+", " ", value).strip()


def _normalize_label(value: str) -> str:
    """Normalize human-readable labels without removing accents."""
    value = re.sub(r"\s+", " ", (value or "").strip())
    return value.casefold().title() if value else ""


def _value(row: dict[str, object], *names: str) -> str:
    normalized: dict[str, str] = {}
    for key, value in row.items():
        if not isinstance(key, str) or not key.strip():
            continue
        normalized_key = _key(key)
        if normalized_key and not normalized.get(normalized_key):
            normalized[normalized_key] = _first_non_empty_scalar(value)
    for name in names:
        if normalized.get(_key(name)):
            return normalized[_key(name)]
    return ""


def _parse_number(value: str) -> float | None:
    cleaned = (value or "").strip().replace("\xa0", "").replace(" ", "")
    if not cleaned:
        return None
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    else:
        cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_date(value: str) -> date | None:
    value = (value or "").strip()
    for fmt in DVF_DATE_FORMATS:
        try:
            return datetime.strptime(value[:10], fmt).date()
        except ValueError:
            continue
    return None


def _decode_payload(payload: bytes) -> str:
    text = payload.decode("utf-8-sig", errors="replace")
    if "\ufffd" in text:
        text = payload.decode("latin-1")
    return text


def _read_csv_payload(payload: bytes) -> list[dict[str, str]]:
    text = _decode_payload(payload)
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
    except csv.Error:
        dialect = csv.excel
        header = sample.splitlines()[0] if sample.splitlines() else ""
        dialect.delimiter = next(
            (delimiter for delimiter in (";", "|", ",", "\t") if delimiter in header),
            ",",
        )
    return list(csv.DictReader(io.StringIO(text, newline=""), dialect=dialect))


def _read_input_payload(payload: bytes, origin: str) -> list[dict[str, str]]:
    if not is_zipfile(io.BytesIO(payload)):
        return _read_csv_payload(payload)
    with ZipFile(io.BytesIO(payload)) as archive:
        members = [
            member for member in archive.infolist()
            if not member.is_dir() and Path(member.filename).suffix.casefold() in {".txt", ".csv"}
        ]
        if not members:
            raise ValueError(f"Archive DVF sans fichier CSV/TXT lisible: {origin}")
        return _read_csv_payload(archive.read(members[0]))


def _read_rows(path: Path | None, source_url: str | None) -> tuple[list[dict[str, str]], str]:
    if path and source_url:
        raise ValueError("Choisir --input ou --source-url, pas les deux.")
    if source_url:
        with urlopen(source_url, timeout=30) as response:  # explicit opt-in only
            payload = response.read()
        origin = source_url
    elif path:
        payload = path.read_bytes()
        origin = str(path)
    else:
        raise ValueError("--input est requis (ou --source-url pour un téléchargement explicite).")
    return _read_input_payload(payload, origin), origin


def parse_dvf_rows(
    rows: list[dict[str, str]],
    *,
    city: str | None = None,
    department: str | None = None,
    limit: int | None = None,
) -> tuple[list[dict[str, object]], Counter[str]]:
    """Keep only aggregate, usable fields and report rejected rows."""
    report: Counter[str] = Counter()
    parsed: list[dict[str, object]] = []
    wanted_city = _normalize_label(city) if city else None
    wanted_department = department.casefold().replace(" ", "") if department else None
    for row in rows:
        commune = _normalize_label(_value(row, "commune", "nom commune"))
        postal = _value(row, "code_postal", "code postal", "code postal commune")
        dept = re.sub(r"\s+", "", _value(
            row, "code_departement", "code département", "departement", "département"
        ))
        if wanted_city and commune != wanted_city:
            report["filtered_city"] += 1
            continue
        if wanted_department and not (
            dept.casefold().replace(" ", "") == wanted_department
            or postal.casefold().replace(" ", "").startswith(wanted_department)
        ):
            report["filtered_department"] += 1
            continue
        transaction_date = _parse_date(_value(row, "date_mutation", "date mutation"))
        price = _parse_number(_value(row, "valeur_fonciere", "valeur fonciere", "valeur foncière"))
        surface = _parse_number(_value(
            row, "surface_reelle_bati", "surface_reelle_batie",
            "surface réelle bati", "surface réelle bâtie", "surface reelle bati", "surface reelle batie",
        ))
        if not transaction_date:
            report["missing_or_invalid_date"] += 1
            continue
        if transaction_date > date.today():
            report["future_date"] += 1
            continue
        if price is None or price <= 0:
            report["missing_or_invalid_price"] += 1
            continue
        if surface is None or surface <= 0:
            report["missing_or_invalid_surface"] += 1
            continue
        property_type = _normalize_label(_value(row, "type_local", "type local"))
        source_id = _value(
            row, "identifiant de document", "identifiant_document",
            "id mutation", "id_mutation", "reference document", "reference_document",
        )
        source_key = source_id or "|".join((
            transaction_date.isoformat(), str(price), str(surface),
            commune.casefold(), postal, property_type.casefold(),
        ))
        price_per_m2 = price / surface
        is_outlier = not (
            MIN_PLAUSIBLE_PRICE_PER_M2 <= price_per_m2 <= MAX_PLAUSIBLE_PRICE_PER_M2
        )
        if is_outlier:
            report["outlier_price_per_m2"] += 1
        parsed.append({
            "transaction_date": transaction_date,
            "sale_price": price,
            "surface_m2": surface,
            "city": commune,
            "postal_code": postal,
            "property_type": property_type,
            "department": dept,
            "source_key": source_key,
            "price_per_m2": price_per_m2,
            "quality_flag": "outlier_price_per_m2" if is_outlier else "",
        })
        if limit and len(parsed) >= limit:
            break
    unique: list[dict[str, object]] = []
    seen_keys: set[str] = set()
    for item in parsed:
        source_key = str(item["source_key"])
        if source_key in seen_keys:
            report["source_duplicates"] += 1
            continue
        seen_keys.add(source_key)
        unique.append(item)
    parsed = unique
    report["usable"] = len(parsed)
    return parsed, report


def import_dvf(
    db,
    *,
    organization_id: int,
    property_id: int,
    input_path: Path | None = None,
    source_url: str | None = None,
    millesime: str = "non précisé",
    city: str | None = None,
    department: str | None = None,
    limit: int | None = None,
) -> dict[str, int]:
    rows, origin = _read_rows(input_path, source_url)
    organization = db.get(Organization, organization_id)
    property_ = db.get(Property, property_id)
    if not organization or not property_ or property_.organization_id != organization_id:
        raise ValueError("Organisation ou bien cible introuvable, ou non rattaché à l'organisation.")
    parsed, report = parse_dvf_rows(rows, city=city, department=department, limit=limit)
    added = 0
    duplicates = int(report.get("source_duplicates", 0))
    for item in parsed:
        quality_note = (
            f" Qualité: {item['quality_flag']}."
            if item.get("quality_flag") else ""
        )
        notes = (
            f"Source: {SOURCE_NAME}; millésime: {millesime}; URL: "
            f"{source_url or OFFICIAL_DVF_URL}; fichier: {origin}. "
            "Données agrégées, sans adresse ni donnée personnelle."
            f"{quality_note}"
        )
        query = db.query(AgencyComparable).filter(
            AgencyComparable.organization_id == organization_id,
            AgencyComparable.property_id == property_id,
            AgencyComparable.source == SOURCE_NAME,
            AgencyComparable.transaction_date == item["transaction_date"],
            AgencyComparable.sale_price == item["sale_price"],
            AgencyComparable.surface_m2 == item["surface_m2"],
            AgencyComparable.city == item["city"],
        )
        if query.first():
            duplicates += 1
            continue
        db.add(AgencyComparable(
            organization_id=organization_id,
            property_id=property_id,
            source=SOURCE_NAME,
            address="",
            city=str(item["city"]),
            surface_m2=float(item["surface_m2"]),
            sale_price=float(item["sale_price"]),
            transaction_date=item["transaction_date"],
            condition=str(item["property_type"] or "unknown")[:40],
            notes=notes,
        ))
        added += 1
    db.commit()
    return {"read": len(rows), "added": added, "duplicates": duplicates, **dict(report)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Fichier DVF/DVF+ déjà téléchargé (CSV ou séparé par ;) .")
    parser.add_argument("--source-url", help="Téléchargement explicite d'un fichier public.")
    parser.add_argument("--organization-id", type=int, required=True)
    parser.add_argument("--property-id", type=int, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--city")
    parser.add_argument("--department")
    parser.add_argument("--millesime", default="non précisé")
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit doit être positif.")
    Base.metadata.create_all(bind=engine)
    try:
        with SessionLocal() as db:
            print(import_dvf(
                db, organization_id=args.organization_id, property_id=args.property_id,
                input_path=args.input, source_url=args.source_url, millesime=args.millesime,
                city=args.city, department=args.department, limit=args.limit,
            ))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
