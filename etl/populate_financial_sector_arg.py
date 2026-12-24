#!/usr/bin/env python3
"""Load Argentina's main financial-sector indicators into Dolt.

Run from the repository root:
    DOLT_DB=mysql://user:@localhost:3306/macroeconomia FINANCIAL_DAYS_BACK=30 python etl/populate_financial_sector_arg.py
FINANCIAL_DAYS_BACK optionally sets the daily refresh window.

The source is the BCRA Monetary Statistics API v4. The series are selected by
their fixed official identifiers: international reserves (1), reserve changes
from currency purchases (78), M2 (109), private-bank BADLAR TNA (7), and
private-bank TAMAR TNA (44).

The destination tables must already exist; schema changes are managed separately.

Monthly BCRA balance data comes from the official din1_ser.txt dataset. Its
source values are thousands of ARS and are converted here to millions of ARS.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
import re
from urllib.parse import urljoin

import pdfplumber
import requests
from openpyxl import load_workbook

sys.path.insert(0, os.path.dirname(__file__))

from utils.db_manager import DoltDBManager


LOGGER = logging.getLogger(__name__)

API_URL = "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias"
MONTHLY_BALANCE_URL = (
    "https://www.bcra.gob.ar/archivos/Pdfs/"
    "PublicacionesEstadisticas/din1_ser.txt"
)
BCRA_SITE = "https://www.bcra.gob.ar"
RESERVE_LIQUIDITY_INDEX_URL = (
    f"{BCRA_SITE}/wp-json/bcra/v1/planillas-fmi?lang=es"
)
BANK_REPORT_INDEX_URL = (
    f"{BCRA_SITE}/wp-json/bcra/v1/publicaciones"
    "?category=informe-sobre-bancos&lang=es&total=true"
)
TABLE_NAME = "financial_sector_argentina"
BALANCE_TABLE_NAME = "bcra_balance_argentina"
DEFAULT_DAYS_BACK = 30
DEFAULT_START_DATE = date(2017, 1, 1)
PAGE_SIZE = 3000

FINANCIAL_SERIES = {
    "reservas_internacionales_millones_usd": 1,
    "activos_reserva_millones_usd": 75,
    "compras_divisas_millones_usd": 78,
    "repo_externo_millones_usd": 76,
    "asignaciones_deg_2009_millones_usd": 83,
    "m2_millones_ars": 109,
    "base_monetaria_millones_ars": 15,
    "cuentas_corrientes_entidades_bcra_millones_ars": 19,
    "pases_pasivos_bcra_millones_ars": 152,
    "leliq_notalq_millones_ars": 155,
    "tenencias_lefi_entidades_millones_ars": 196,
    "creditos_sector_privado_millones_ars": 26,
    "creditos_sector_privado_millones_usd": 1355,
    "depositos_sector_privado_millones_usd": 1564,
    "badlar_bancos_privados_tna": 7,
    "tamar_bancos_privados_tna": 44,
}

SUPPLEMENTAL_COLUMNS = {
    "reservas_netas_liquidez_millones_usd": "DECIMAL(20,4)",
    "drenajes_netos_corto_plazo_millones_usd": "DECIMAL(20,4)",
    "morosidad_sector_privado_porcentaje": "DECIMAL(12,6)",
    "morosidad_empresas_porcentaje": "DECIMAL(12,6)",
    "morosidad_familias_porcentaje": "DECIMAL(12,6)",
}
BACKFILL_COLUMNS = (
    "creditos_sector_privado_millones_ars",
    "creditos_sector_privado_millones_usd",
    "depositos_sector_privado_millones_usd",
)

MONTHLY_BALANCE_SERIES = {
    "activos_externos_netos_millones_ars": 86,
    "oro_divisas_netos_millones_ars": 87,
    "aportes_organismos_internacionales_millones_ars": 89,
    "obligaciones_organismos_internacionales_millones_ars": 90,
    "activos_sector_oficial_millones_ars": 91,
    "activos_gobierno_nacional_millones_ars": 93,
    "adelantos_transitorios_millones_ars": 94,
    "titulos_publicos_millones_ars": 95,
    "creditos_entidades_financieras_millones_ars": 102,
    "fuentes_absorcion_millones_ars": 103,
    "depositos_totales_bcra_millones_ars": 104,
    "depositos_oficiales_bcra_millones_ars": 105,
    "depositos_gobierno_nacional_millones_ars": 106,
    "depositos_oficiales_moneda_extranjera_millones_ars": 107,
    "otras_obligaciones_millones_ars": 110,
    "depositos_entidades_moneda_extranjera_millones_ars": 111,
    "titulos_emitidos_bcra_millones_ars": 112,
    "cuentas_varias_netas_millones_ars": 113,
    "base_monetaria_millones_ars": 114,
}

TABLE_COLUMNS = {
    TABLE_NAME: {
        "periodo": "date",
        **{
            column: "decimal(12,6)" if column.endswith("_tna") else "decimal(20,4)"
            for column in FINANCIAL_SERIES
        },
        **{
            column: sql_type.lower()
            for column, sql_type in SUPPLEMENTAL_COLUMNS.items()
        },
    },
    BALANCE_TABLE_NAME: {
        "periodo": "date",
        **{column: "decimal(20,4)" for column in MONTHLY_BALANCE_SERIES},
    },
}


def validate_schema(db: DoltDBManager) -> None:
    """Check the existing schema without creating or modifying any table."""
    available = {
        next(iter(row.values())) for row in db.query("SHOW TABLES")
    }
    errors = []
    for table, expected in TABLE_COLUMNS.items():
        if table not in available:
            errors.append(f"{table}: table is missing")
            continue
        columns = {
            row["Field"]: row for row in db.query(f"SHOW COLUMNS FROM {table}")
        }
        missing = expected.keys() - columns.keys()
        if missing:
            errors.append(f"{table}: missing columns: {', '.join(sorted(missing))}")
        primary_key = [name for name, row in columns.items() if row["Key"] == "PRI"]
        if primary_key != ["periodo"]:
            errors.append(f"{table}: primary key must be periodo only")
        for name, sql_type in expected.items():
            if name not in columns:
                continue
            column = columns[name]
            if column["Type"].lower().replace(" ", "") != sql_type:
                errors.append(f"{table}.{name}: expected {sql_type}, got {column['Type']}")
            if name != "periodo" and column["Null"] != "YES":
                errors.append(f"{table}.{name}: must allow missing observations (NULL)")
        for name in columns.keys() - expected.keys():
            column = columns[name]
            if (
                column["Null"] == "NO"
                and column["Default"] is None
                and not column["Extra"]
            ):
                errors.append(f"{table}.{name}: required column has no ETL mapping or default")
    if errors:
        raise ValueError(
            "Financial-sector schema is incompatible; no data was written. "
            "Apply a reviewed schema migration separately. " + "; ".join(errors)
        )


def require_clean_database(db: DoltDBManager) -> None:
    """Keep pending merges and other uncommitted work out of this ETL commit."""
    merging = db.query("SELECT is_merging FROM dolt_merge_status")
    if any(row["is_merging"] for row in merging):
        raise RuntimeError("Dolt has a pending merge; resolve it before running the ETL")
    changes = db.query("SELECT table_name, status FROM dolt_status")
    if changes:
        tables = ", ".join(sorted({row["table_name"] for row in changes}))
        raise RuntimeError(f"Dolt has uncommitted changes in {tables}; leave a clean database first")


def parse_localized_decimal(value: object) -> Decimal:
    """Parse Spanish or English thousands/decimal separators."""
    text = str(value).strip().replace(" ", "")
    if not text:
        raise ValueError("An empty source value is not a published zero")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(".", "").replace(",", ".")
    return Decimal(text)


def fetch_series(
    series_id: int,
    start_date: date,
    end_date: date,
    *,
    session=requests,
) -> dict[date, Decimal]:
    """Fetch every observation for one BCRA series in a date range."""
    observations: dict[date, Decimal] = {}
    offset = 0

    while True:
        response = session.get(
            f"{API_URL}/{series_id}",
            params={
                "desde": start_date.isoformat(),
                "hasta": end_date.isoformat(),
                "offset": offset,
                "limit": PAGE_SIZE,
            },
            timeout=45,
        )
        response.raise_for_status()
        payload = response.json()

        if payload.get("status") != 200:
            raise RuntimeError(
                f"BCRA returned status {payload.get('status')} "
                f"for series {series_id}"
            )

        results = payload.get("results") or []
        detail = results[0].get("detalle", []) if results else []

        for item in detail:
            if item.get("valor") is None:
                continue
            period = datetime.strptime(item["fecha"], "%Y-%m-%d").date()
            if not start_date <= period <= end_date:
                raise ValueError(f"BCRA series {series_id} returned an out-of-range date: {period}")
            value = Decimal(str(item["valor"]))
            if period in observations and observations[period] != value:
                raise ValueError(f"BCRA series {series_id} has conflicting values for {period}")
            observations[period] = value

        count = (
            payload.get("metadata", {})
            .get("resultset", {})
            .get("count", len(detail))
        )
        offset += len(detail)

        if not detail or offset >= count or len(detail) < PAGE_SIZE:
            break

    return observations


def fetch_financial_sector(
    start_date: date,
    end_date: date,
    *,
    session=requests,
) -> list[dict]:
    """Fetch and outer-join the official series by observation date."""
    if start_date > end_date:
        raise ValueError("start_date cannot be after end_date")

    values_by_column = {
        column: fetch_series(
            series_id,
            start_date,
            end_date,
            session=session,
        )
        for column, series_id in FINANCIAL_SERIES.items()
    }

    periods = sorted({
        period
        for values in values_by_column.values()
        for period in values
    })

    rows = [
        {
            "periodo": period,
            **{
                column: values.get(period)
                for column, values in values_by_column.items()
            },
        }
        for period in periods
    ]

    LOGGER.info(
        "Fetched %s financial-sector dates from %s through %s",
        len(rows),
        start_date,
        end_date,
    )
    return rows


def fetch_monthly_balance(
    start_date: date,
    *,
    session=requests,
) -> list[dict]:
    """Fetch selected monthly analytical-balance series from BCRA TXT."""
    response = session.get(MONTHLY_BALANCE_URL, timeout=60)
    response.raise_for_status()

    columns_by_id = {
        series_id: column
        for column, series_id in MONTHLY_BALANCE_SERIES.items()
    }
    rows_by_period: dict[date, dict] = {}

    for line in response.text.splitlines():
        parts = line.strip().split(";")
        if len(parts) != 3:
            continue

        try:
            series_id = int(parts[0])
        except ValueError:
            continue

        column = columns_by_id.get(series_id)
        if column is None or not parts[2]:
            continue

        period = datetime.strptime(parts[1], "%d/%m/%Y").date()
        if period < start_date:
            continue

        row = rows_by_period.setdefault(period, {"periodo": period})
        row[column] = Decimal(parts[2].replace(",", ".")) / Decimal("1000")

    rows = []
    for period in sorted(rows_by_period):
        source = rows_by_period[period]
        rows.append({
            "periodo": period,
            **{
                column: source.get(column)
                for column in MONTHLY_BALANCE_SERIES
            },
        })

    LOGGER.info("Fetched %s monthly BCRA balance periods", len(rows))
    return rows


def _first_numeric_cell(row: list[object]) -> Decimal:
    for value in row[1:]:
        if value not in (None, ""):
            try:
                return parse_localized_decimal(value)
            except Exception:
                continue
    raise ValueError(f"No numeric value found in NEDD row: {row!r}")


def parse_reserve_liquidity_pdf(content: bytes) -> dict:
    """Parse the BCRA/FMI reserve-liquidity template.

    The liquidity RIN subtracts the monetary authority's loans, deposits,
    repos and other predetermined foreign-currency drains with residual
    maturity of up to one year. It excludes non-deliverable derivatives that
    settle in local currency, the separate central-government column and IMF
    programme-target valuation adjustments.
    """
    with pdfplumber.open(BytesIO(content)) as pdf:
        if len(pdf.pages) < 2:
            raise ValueError("Reserve-liquidity PDF has fewer than two pages")

        first_page_text = pdf.pages[0].extract_text() or ""
        match = re.search(r"(\d{2}/\d{2}/\d{2,4})", first_page_text)
        if not match:
            raise ValueError("Reserve-liquidity PDF has no reporting date")
        date_format = "%d/%m/%Y" if len(match.group(1)) == 10 else "%d/%m/%y"
        period = datetime.strptime(match.group(1), date_format).date()

        assets_table = max(pdf.pages[0].extract_tables(), key=len)
        flows_table = max(pdf.pages[1].extract_tables(), key=len)
        assets_row = next(
            row for row in assets_table
            if (row[0] or "").startswith("A. Activos de reserva oficiales")
        )
        gross_reserves = _first_numeric_cell(assets_row)

        flow_prefixes = (
            "1. Préstamos en moneda extranjera",
            "3. Otros",
        )
        flows = []
        for prefix in flow_prefixes:
            row = next(
                row for row in flows_table
                if (row[0] or "").startswith(prefix)
            )
            flows.append(_first_numeric_cell(row))

    net_flows = sum(flows, Decimal("0"))
    return {
        "periodo": period,
        "reservas_netas_liquidez_millones_usd": gross_reserves + net_flows,
        "drenajes_netos_corto_plazo_millones_usd": -net_flows,
    }


def fetch_reserve_liquidity(
    start_date: date,
    *,
    session=requests,
) -> list[dict]:
    """Fetch monthly BCRA/FMI reserve-liquidity templates."""
    response = session.get(RESERVE_LIQUIDITY_INDEX_URL, timeout=45)
    response.raise_for_status()
    items = response.json().get("data", {}).get("items", [])
    rows = []

    for item in reversed(items):
        url = urljoin(BCRA_SITE, item.get("url", ""))
        filename_match = re.search(r"temp(\d{2})(\d{2})\.pdf", url, re.I)
        if not filename_match:
            continue
        month, short_year = map(int, filename_match.groups())
        current_short_year = date.today().year % 100
        year = (
            2000 + short_year
            if short_year <= current_short_year
            else 1900 + short_year
        )
        approximate_period = date(year, month, 1)
        if approximate_period < start_date.replace(day=1):
            continue

        pdf_response = session.get(url, timeout=60)
        pdf_response.raise_for_status()
        row = parse_reserve_liquidity_pdf(pdf_response.content)
        if row["periodo"] >= start_date:
            rows.append(row)

    LOGGER.info("Fetched %s monthly reserve-liquidity periods", len(rows))
    return rows


def _latest_bank_report_workbook(*, session=requests) -> bytes:
    response = session.get(BANK_REPORT_INDEX_URL, timeout=45)
    response.raise_for_status()
    publications = (
        response.json().get("data", {}).get("publicaciones", [])
    )
    if not publications:
        raise ValueError("BCRA bank-report index returned no publications")

    for publication in publications:
        report_url = publication.get("url")
        if not report_url:
            continue

        report = session.get(report_url, timeout=45)
        report.raise_for_status()
        workbook_match = re.search(
            r'href=["\']([^"\']*informe-bancos-serie[^"\']*\.xlsx(?:\?[^"\']*)?)["\']',
            report.text,
            re.I,
        )
        if not workbook_match:
            LOGGER.warning(
                "BCRA bank report %s has no data-series workbook; trying the previous report",
                publication.get("periodo", report_url),
            )
            continue

        workbook_url = urljoin(report_url, workbook_match.group(1))
        workbook = session.get(workbook_url, timeout=60)
        workbook.raise_for_status()
        LOGGER.info(
            "Using BCRA bank-report workbook for %s",
            publication.get("periodo", workbook_url),
        )
        return workbook.content

    raise ValueError("BCRA bank reports have no available data-series workbook")


def _credit_quality_column_indexes(sheet) -> dict[str, int | None]:
    """Locate published delinquency ratios from the workbook headers."""
    header_rows = list(sheet.iter_rows(
        min_row=1,
        max_row=min(50, sheet.max_row),
        values_only=True,
    ))
    group_starts: dict[str, int] = {}
    direct_columns: dict[str, int] = {}
    ratio_columns: set[int] = set()

    for row in header_rows:
        for column, value in enumerate(row):
            label = " ".join(str(value or "").casefold().split())
            if not label:
                continue

            is_ratio_column = (
                (
                    "ratio de irregularidad" in label
                    and "crédito" not in label
                )
                or (
                    "non-performing ratio" in label
                    and "financing" not in label
                )
                or (
                    "tasa de morosidad" in label
                    or "morosidad" in label
                )
                or (
                    "non-performing" in label
                    and "financing" not in label
                )
            )
            if is_ratio_column:
                ratio_columns.add(column)
            if "sector privado" in label or "private sector" in label:
                group_starts.setdefault("private", column)
            elif "familias" in label or "households" in label:
                group_starts.setdefault("households", column)
            elif "empresas" in label or "companies" in label:
                group_starts.setdefault("companies", column)
            if label in {
                "sistema", "system", "total sector privado", "total private sector",
                "sector privado", "private sector",
            }:
                direct_columns.setdefault("private", column)

            if label in {"familias", "households"}:
                direct_columns.setdefault("households", column)
            elif label in {"empresas", "companies"}:
                direct_columns.setdefault("companies", column)

    indexes: dict[str, int | None] = {
        "private": None,
        "companies": None,
        "households": None,
    }
    ordered_groups = sorted(
        group_starts.items(),
        key=lambda item: item[1],
    )
    for position, (group, start_column) in enumerate(ordered_groups):
        end_column = (
            ordered_groups[position + 1][1]
            if position + 1 < len(ordered_groups)
            else sheet.max_column
        )
        indexes[group] = next(
            (
                column
                for column in sorted(ratio_columns)
                if start_column <= column < end_column
            ),
            None,
        )

    for group, column in direct_columns.items():
        if indexes[group] is None:
            indexes[group] = column

    if indexes["private"] is None:
        raise ValueError(
            "BCRA bank-report workbook has no private-sector delinquency column"
        )
    return indexes


def _credit_quality_sheet(workbook):
    """Find the official ratio chart; chart numbers change between reports."""
    candidates = []
    for sheet in workbook:
        titles = {
            " ".join(str(value or "").casefold().split())
            for row in sheet.iter_rows(min_row=1, max_row=min(15, sheet.max_row), values_only=True)
            for value in row
        }
        # Older reports identify the chart only by its grouped headers.
        grouped_headers = {
            "sector privado / private sector",
            "familias / households",
            "ratio de irregularidad (eje der.)",
        }
        has_private_morosidad = any(
            "sector privado" in title
            and ("morosidad" in title or "irregularidad" in title)
            for title in titles
        )
        if (
            "ratio de irregularidad del crédito al sector privado" in titles
            or "tasa de morosidad del crédito al sector privado" in titles
            or "credit quality" in titles
            or has_private_morosidad
            or grouped_headers <= titles
        ):
            indexes = _credit_quality_column_indexes(sheet)
            # Prefer the summary chart, which also publishes companies.
            if indexes["companies"] is not None:
                return sheet
            candidates.append(sheet)
    if candidates:
        return candidates[0]
    raise ValueError("BCRA bank-report workbook has no private-sector delinquency sheet")


def fetch_credit_quality(
    start_date: date,
    *,
    session=requests,
) -> list[dict]:
    """Fetch monthly private-credit delinquency ratios from BCRA."""
    workbook = load_workbook(
        BytesIO(_latest_bank_report_workbook(session=session)),
        read_only=True,
        data_only=True,
    )
    sheet = _credit_quality_sheet(workbook)
    indexes = _credit_quality_column_indexes(sheet)
    rows = []

    for values in sheet.iter_rows(values_only=True):
        raw_period = values[0]
        if isinstance(raw_period, datetime):
            period = raw_period.date()
        elif isinstance(raw_period, date):
            period = raw_period
        else:
            continue
        private_value = values[indexes["private"]]
        if period < start_date or private_value is None:
            continue
        rows.append({
            "periodo": period,
            "morosidad_sector_privado_porcentaje": Decimal(str(private_value)),
            "morosidad_empresas_porcentaje": (
                Decimal(str(values[indexes["companies"]]))
                if indexes["companies"] is not None
                and values[indexes["companies"]] is not None
                else None
            ),
            "morosidad_familias_porcentaje": (
                Decimal(str(values[indexes["households"]]))
                if indexes["households"] is not None
                and values[indexes["households"]] is not None
                else None
            ),
        })

    workbook.close()
    LOGGER.info("Fetched %s monthly credit-quality periods", len(rows))
    return rows


def get_start_date(db: DoltDBManager, days_back: int) -> date:
    if days_back <= 0:
        raise ValueError("days_back must be greater than zero")

    result = db.query(
        f"SELECT MAX(periodo) AS latest_period FROM {TABLE_NAME}"
    )
    latest = result[0]["latest_period"] if result else None

    if latest is None:
        configured = os.getenv("FINANCIAL_START_DATE")
        return (
            date.fromisoformat(configured)
            if configured
            else DEFAULT_START_DATE
        )

    if isinstance(latest, datetime):
        latest = latest.date()
    elif isinstance(latest, str):
        latest = date.fromisoformat(latest)

    return min(latest, date.today() - timedelta(days=days_back))


def needs_daily_backfill(db: DoltDBManager) -> bool:
    expressions = ", ".join(
        f"MIN(CASE WHEN {column} IS NOT NULL THEN periodo END) AS c{index}"
        for index, column in enumerate(BACKFILL_COLUMNS)
    )
    result = db.query(f"SELECT {expressions} FROM {TABLE_NAME}")
    if not result:
        return True
    latest_acceptable_start = DEFAULT_START_DATE + timedelta(days=7)
    for value in result[0].values():
        if value is None:
            return True
        if isinstance(value, datetime):
            value = value.date()
        elif isinstance(value, str):
            value = date.fromisoformat(value)
        if value > latest_acceptable_start:
            return True
    return False


def get_supplemental_start_date(
    db: DoltDBManager,
    column: str,
    days_back: int = 62,
) -> date:
    result = db.query(
        f"SELECT MAX(periodo) AS latest_period FROM {TABLE_NAME} "
        f"WHERE {column} IS NOT NULL"
    )
    latest = result[0]["latest_period"] if result else None
    if latest is None:
        return DEFAULT_START_DATE
    if isinstance(latest, datetime):
        latest = latest.date()
    elif isinstance(latest, str):
        latest = date.fromisoformat(latest)
    return latest - timedelta(days=days_back)


def upsert_financial_sector(db: DoltDBManager, rows: list[dict]) -> None:
    if not rows:
        LOGGER.info("No financial-sector observations to store")
        return

    value_columns = list(FINANCIAL_SERIES)
    columns = ["periodo", *value_columns]
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(
        f"{column}=COALESCE(VALUES({column}), {column})" for column in value_columns
    )
    sql = (
        f"INSERT INTO {TABLE_NAME} ({', '.join(columns)}) "
        f"VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )

    for row in rows:
        db.query(sql, tuple(row[column] for column in columns))

    LOGGER.info("Stored %s financial-sector dates", len(rows))


def upsert_monthly_balance(db: DoltDBManager, rows: list[dict]) -> None:
    if not rows:
        LOGGER.info("No BCRA balance observations to store")
        return

    value_columns = list(MONTHLY_BALANCE_SERIES)
    columns = ["periodo", *value_columns]
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(
        f"{column}=COALESCE(VALUES({column}), {column})" for column in value_columns
    )
    sql = (
        f"INSERT INTO {BALANCE_TABLE_NAME} ({', '.join(columns)}) "
        f"VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )

    for row in rows:
        db.query(sql, tuple(row[column] for column in columns))

    LOGGER.info("Stored %s monthly BCRA balance periods", len(rows))


def upsert_supplemental_rows(
    db: DoltDBManager,
    rows: list[dict],
    value_columns: tuple[str, ...],
    label: str,
) -> None:
    """Upsert sparse monthly fields without clearing daily observations."""
    if not rows:
        LOGGER.info("No %s observations to store", label)
        return

    columns = ["periodo", *value_columns]
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(
        f"{column}=COALESCE(VALUES({column}), {column})" for column in value_columns
    )
    sql = (
        f"INSERT INTO {TABLE_NAME} ({', '.join(columns)}) "
        f"VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )
    for row in rows:
        db.query(sql, tuple(row.get(column) for column in columns))

    LOGGER.info("Stored %s %s periods", len(rows), label)


def validate_rows(rows: list[dict], columns: dict[str, str], label: str) -> None:
    """Reject duplicate keys and invalid values before any write starts."""
    periods = set()
    for row in rows:
        period = row.get("periodo")
        if type(period) is not date or period in periods:
            raise ValueError(f"{label}: invalid or duplicate reporting date: {period}")
        periods.add(period)
        for column, value in row.items():
            if column == "periodo" or value is None:
                continue
            if column not in columns:
                raise ValueError(f"{label}: unmapped column {column}")
            if not isinstance(value, Decimal) or not value.is_finite():
                raise ValueError(f"{label}.{column}: expected a finite Decimal")
            match = re.fullmatch(r"decimal\((\d+),(\d+)\)", columns[column])
            precision, scale = map(int, match.groups())
            limit = Decimal(10) ** (precision - scale)
            if abs(value) >= limit:
                raise ValueError(f"{label}.{column}: value exceeds {columns[column]}")
            rounded = value.quantize(Decimal(1).scaleb(-scale))
            if abs(rounded) >= limit:
                raise ValueError(f"{label}.{column}: value exceeds {columns[column]}")
            row[column] = rounded


def main() -> None:
    days_back = int(os.getenv("FINANCIAL_DAYS_BACK", DEFAULT_DAYS_BACK))
    if days_back <= 0:
        raise ValueError("FINANCIAL_DAYS_BACK must be greater than zero")
    db = DoltDBManager()

    try:
        db.connect()
        validate_schema(db)
        require_clean_database(db)
        start_date = (
            DEFAULT_START_DATE
            if needs_daily_backfill(db)
            else get_start_date(db, days_back)
        )
        rows = fetch_financial_sector(start_date, date.today())
        liquidity_start = get_supplemental_start_date(
            db,
            "reservas_netas_liquidez_millones_usd",
        )
        liquidity_rows = fetch_reserve_liquidity(liquidity_start)
        credit_quality_rows = fetch_credit_quality(DEFAULT_START_DATE)
        balance_rows = fetch_monthly_balance(DEFAULT_START_DATE)

        for batch, table, label in (
            (rows, TABLE_NAME, "daily financial series"),
            (liquidity_rows, TABLE_NAME, "reserve liquidity"),
            (credit_quality_rows, TABLE_NAME, "credit quality"),
            (balance_rows, BALANCE_TABLE_NAME, "monthly balance"),
        ):
            validate_rows(batch, TABLE_COLUMNS[table], label)

        with db.transaction():
            require_clean_database(db)
            upsert_financial_sector(db, rows)
            upsert_supplemental_rows(
                db,
                liquidity_rows,
                (
                    "reservas_netas_liquidez_millones_usd",
                    "drenajes_netos_corto_plazo_millones_usd",
                ),
                "reserve-liquidity",
            )
            upsert_supplemental_rows(
                db,
                credit_quality_rows,
                (
                    "morosidad_sector_privado_porcentaje",
                    "morosidad_empresas_porcentaje",
                    "morosidad_familias_porcentaje",
                ),
                "credit-quality",
            )
            upsert_monthly_balance(db, balance_rows)
            for table_name in TABLE_COLUMNS:
                db.dolt_add(table_name)
            result = db.dolt_commit(
                "Update Argentina financial-sector data - "
                f"{datetime.now():%Y-%m-%d %H:%M:%S}"
            )
        LOGGER.info("Financial-sector load completed: %s", result)
    finally:
        db.disconnect()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s:%(name)s:%(message)s",
    )
    main()
