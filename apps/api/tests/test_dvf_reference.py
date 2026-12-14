import csv
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import AgencyComparable, Organization, Property
from scripts.import_dvf_reference import _read_csv_payload, import_dvf, parse_dvf_rows


def test_parse_official_2026_s1_date_format():
    rows = [{
        "date_mutation": "08/01/2026",
        "valeur_fonciere": "300000",
        "surface_reelle_bati": "75",
        "commune": "Lyon",
        "code_postal": "69002",
    }]

    parsed, report = parse_dvf_rows(rows)

    assert report["usable"] == 1
    assert parsed[0]["transaction_date"] == date(2026, 1, 8)


def test_parse_official_variants_filters_and_reports():
    rows = [
        {"Date mutation": "15/06/2025", "Valeur foncière": "300 000,00", "Surface réelle bâtie": "75",
         "Type local": "Appartement", "Commune": "Lyon", "Code postal": "69002"},
        {"date_mutation": "invalid", "valeur_fonciere": "10", "surface_reelle_bati": "20", "commune": "Lyon", "code_postal": "69002"},
        {"date_mutation": "2025-06-15", "valeur_fonciere": "1", "surface_reelle_bati": "20", "commune": "Paris",
         "code_postal": "75001"},
    ]
    parsed, report = parse_dvf_rows(rows, city="Lyon", department="69")
    assert parsed[0]["transaction_date"] == date(2025, 6, 15)
    assert parsed[0]["sale_price"] == 300000
    assert report["usable"] == 1
    assert report["missing_or_invalid_date"] == 1
    assert report["filtered_city"] == 1


def test_read_official_pipe_delimited_row_and_exact_date_header():
    payload = (
        "Identifiant de document|Date mutation|Valeur fonciere|Code postal|Commune|"
        "Code departement|Type local|Surface reelle bati\n"
        "doc-1|08/01/2026|300000,00|69002|Lyon|69|Appartement|75\n"
    ).encode("utf-8")

    rows = _read_csv_payload(payload)
    parsed, report = parse_dvf_rows(rows)

    assert "Date mutation" in rows[0]
    assert parsed[0]["transaction_date"] == date(2026, 1, 8)
    assert report["missing_or_invalid_date"] == 0
    assert report["usable"] == 1


def test_parse_duplicate_header_and_extra_column_row():
    rows = [{
        "date_mutation": ["", "15/06/2025"],
        "valeur_fonciere": ["", "300000,00"],
        "surface_reelle_bati": ("", "75"),
        "type_local": ["", "Appartement"],
        "commune": ["", "Lyon"],
        "code_postal": ["", "69002"],
        None: ["unnamed extra column"],
    }]

    parsed, report = parse_dvf_rows(rows)

    assert report["usable"] == 1
    assert parsed[0]["transaction_date"] == date(2025, 6, 15)
    assert parsed[0]["sale_price"] == 300000
    assert parsed[0]["surface_m2"] == 75
    assert parsed[0]["city"] == "Lyon"


def test_parse_rejects_future_dates():
    rows = [{
        "date_mutation": (date.today() + timedelta(days=1)).isoformat(),
        "valeur_fonciere": "300000",
        "surface_reelle_bati": "75",
        "commune": "Lyon",
    }]

    parsed, report = parse_dvf_rows(rows)

    assert parsed == []
    assert report["future_date"] == 1
    assert report["usable"] == 0


def test_parse_normalizes_whitespace_and_flags_price_outlier():
    rows = [{
        "date_mutation": "15/06/2025",
        "valeur_fonciere": "1 000 000,00",
        "surface_reelle_bati": "10",
        "commune": "  Saint   Étienne  ",
        "type_local": "  appartement  ",
    }]

    parsed, report = parse_dvf_rows(rows)

    assert parsed[0]["city"] == "Saint Étienne"
    assert parsed[0]["property_type"] == "Appartement"
    assert report["outlier_price_per_m2"] == 1
    assert parsed[0]["quality_flag"] == "outlier_price_per_m2"


def test_parse_deduplicates_source_rows():
    row = {
        "Identifiant de document": "mutation-1",
        "date_mutation": "15/06/2025",
        "valeur_fonciere": "300000",
        "surface_reelle_bati": "75",
        "commune": "Lyon",
    }

    parsed, report = parse_dvf_rows([row, dict(row)])

    assert len(parsed) == 1
    assert report["source_duplicates"] == 1
    assert report["usable"] == 1


def test_import_is_idempotent_and_attributes_source(tmp_path: Path):
    csv_path = tmp_path / "dvf.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["date_mutation", "valeur_fonciere", "surface_reelle_bati", "type_local", "commune", "code_postal"], delimiter=";")
        writer.writeheader()
        writer.writerow({"date_mutation": "01/01/2025", "valeur_fonciere": "250000", "surface_reelle_bati": "50", "type_local": "Maison", "commune": "Nantes", "code_postal": "44000"})
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        org = Organization(name="Test", brand="AGENCY")
        db.add(org)
        db.flush()
        prop = Property(organization_id=org.id, name="Bien", brand="AGENCY")
        db.add(prop)
        db.flush()
        first = import_dvf(db, organization_id=org.id, property_id=prop.id, input_path=csv_path, millesime="2025")
        second = import_dvf(db, organization_id=org.id, property_id=prop.id, input_path=csv_path, millesime="2025")
        assert first["added"] == 1
        assert second["added"] == 0
        assert second["duplicates"] == 1
        comparable = db.query(AgencyComparable).one()
        assert comparable.source == "DVF public"
        assert "millésime: 2025" in comparable.notes
        assert comparable.address == ""


def test_import_keeps_outlier_and_reports_quality_flag(tmp_path: Path):
    csv_path = tmp_path / "dvf-outlier.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["date_mutation", "valeur_fonciere", "surface_reelle_bati", "commune"],
            delimiter=";",
        )
        writer.writeheader()
        writer.writerow({
            "date_mutation": "01/01/2025",
            "valeur_fonciere": "1000000",
            "surface_reelle_bati": "10",
            "commune": "Lyon",
        })
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        org = Organization(name="Test", brand="AGENCY")
        db.add(org)
        db.flush()
        prop = Property(organization_id=org.id, name="Bien", brand="AGENCY")
        db.add(prop)
        db.flush()

        result = import_dvf(
            db, organization_id=org.id, property_id=prop.id, input_path=csv_path
        )

        assert result["added"] == 1
        assert result["outlier_price_per_m2"] == 1
        assert "outlier_price_per_m2" in db.query(AgencyComparable).one().notes


def test_import_reads_official_style_txt_zip(tmp_path: Path):
    archive_path = tmp_path / "dvf-2025.txt.zip"
    content = (
        "date_mutation;valeur_fonciere;surface_reelle_bati;type_local;commune;code_postal\r\n"
        "15/06/2025;300000,00;75;Appartement;Lyon;69002\r\n"
    ).encode("utf-8")
    with ZipFile(archive_path, "w") as archive:
        archive.writestr("valeursfoncieres-2025.txt", content)

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        org = Organization(name="Test", brand="AGENCY")
        db.add(org)
        db.flush()
        prop = Property(organization_id=org.id, name="Bien", brand="AGENCY")
        db.add(prop)
        db.flush()

        result = import_dvf(
            db, organization_id=org.id, property_id=prop.id, input_path=archive_path
        )

        assert result["read"] == 1
        assert result["added"] == 1
        assert db.query(AgencyComparable).one().city == "Lyon"
