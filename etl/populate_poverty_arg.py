#!/usr/bin/env python3
"""Load INDEC's semiannual poverty and indigence indicators into Dolt."""

from __future__ import annotations

import logging
import os
import re
from datetime import date, datetime
from io import BytesIO
from typing import Any

import pandas as pd
import requests

from utils.db_manager import DoltDBManager


LOGGER = logging.getLogger(__name__)
SOURCE_DIRECTORY = "https://www.indec.gob.ar/ftp/cuadros/sociedad"
TABLE_NAME = "pobreza_argentina"
REGIONAL_TABLE_NAME = "pobreza_regional_argentina"
REGIONS = [
    "Gran Buenos Aires",
    "Cuyo",
    "Noreste",
    "Noroeste",
    "Pampeana",
    "Patagonia",
]
TOTAL_COLUMNS = [
    "pobreza_hogares_pct",
    "pobreza_personas_pct",
    "indigencia_hogares_pct",
    "indigencia_personas_pct",
    "brecha_pobreza_pct",
    "brecha_indigencia_pct",
    "cbt_promedio_hogar_pobre_ars",
    "ingreso_promedio_hogar_pobre_ars",
    "cba_promedio_hogar_indigente_ars",
    "ingreso_promedio_hogar_indigente_ars",
]
REGIONAL_COLUMNS = [
    "region",
    "pobreza_hogares_pct",
    "pobreza_personas_pct",
    "indigencia_hogares_pct",
    "indigencia_personas_pct",
]


def parse_semester(value: Any) -> date:
    text = str(value).lower().replace("º", "°")
    match = re.search(r"([12]).*semestre.*(20\d{2})", text)
    if not match:
        raise ValueError(f"Cannot parse INDEC semester: {value!r}")
    semester, year = int(match.group(1)), int(match.group(2))
    return date(year, 6, 30) if semester == 1 else date(year, 12, 31)


def numeric(value: Any) -> float | None:
    if pd.isna(value):
        return None
    if isinstance(value, str):
        value = value.strip().replace(".", "").replace(",", ".")
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _series_from_rows(
    sheet: pd.DataFrame,
    header_row: int,
    value_rows: dict[str, int],
    first_column: int = 1,
) -> pd.DataFrame:
    records = []
    for column in range(first_column, sheet.shape[1]):
        try:
            period = parse_semester(sheet.iat[header_row, column])
        except ValueError:
            continue
        record = {"periodo": period}
        record.update({
            name: numeric(sheet.iat[row, column])
            for name, row in value_rows.items()
        })
        records.append(record)
    return pd.DataFrame(records)


def _find_row(sheet: pd.DataFrame, text: str, last: bool = False) -> int:
    matches = [
        index for index, value in enumerate(sheet.iloc[:, 0])
        if text.lower() in str(value).lower()
    ]
    if not matches:
        raise ValueError(f"Missing INDEC poverty row: {text}")
    return matches[-1] if last else matches[0]


def _parse_regional_sheet(sheet: pd.DataFrame, prefix: str) -> pd.DataFrame:
    records = []
    region_rows = {
        str(sheet.iat[row, 0]).split(" (")[0]: row
        for row in range(sheet.shape[0])
        if str(sheet.iat[row, 0]).split(" (")[0] in REGIONS
    }
    # INDEC normally uses four columns per semester, but some workbooks
    # contain an extra blank separator near the latest observations. Detect
    # semester headers instead of assuming a fixed stride.
    for column in range(1, sheet.shape[1]):
        try:
            period = parse_semester(sheet.iat[2, column])
        except ValueError:
            continue
        if column + 2 >= sheet.shape[1]:
            continue
        for region in REGIONS:
            row = region_rows.get(region)
            if row is None:
                raise ValueError(f"Missing INDEC region: {region}")
            records.append({
                "periodo": period,
                "region": region,
                f"{prefix}_hogares_pct": numeric(sheet.iat[row, column]),
                f"{prefix}_personas_pct": numeric(sheet.iat[row, column + 2]),
            })
    return pd.DataFrame(records)


def parse_workbook(content: bytes) -> tuple[pd.DataFrame, pd.DataFrame]:
    workbook = BytesIO(content)
    incidence = pd.read_excel(workbook, sheet_name="Cuadro 1", header=None)
    total = _series_from_rows(
        incidence,
        header_row=2,
        value_rows={
            "pobreza_hogares_pct": 5,
            "pobreza_personas_pct": 6,
            "indigencia_hogares_pct": 9,
            "indigencia_personas_pct": 10,
        },
    )

    workbook.seek(0)
    indigence_gap = pd.read_excel(workbook, sheet_name="Cuadro 2.1", header=None)
    indigence = _series_from_rows(
        indigence_gap,
        header_row=17,
        first_column=2,
        value_rows={
            "cba_promedio_hogar_indigente_ars": _find_row(
                indigence_gap, "Canasta Básica Alimentaria promedio", last=True
            ),
            "ingreso_promedio_hogar_indigente_ars": _find_row(
                indigence_gap, "Ingreso total familiar promedio", last=True
            ),
            "brecha_indigencia_pct": _find_row(
                indigence_gap, "Brecha porcentual", last=True
            ),
        },
    )

    workbook.seek(0)
    poverty_gap = pd.read_excel(workbook, sheet_name="Cuadro 2.2", header=None)
    poverty = _series_from_rows(
        poverty_gap,
        header_row=17,
        first_column=2,
        value_rows={
            "cbt_promedio_hogar_pobre_ars": _find_row(
                poverty_gap, "Canasta Básica Total promedio", last=True
            ),
            "ingreso_promedio_hogar_pobre_ars": _find_row(
                poverty_gap, "Ingreso total familiar promedio", last=True
            ),
            "brecha_pobreza_pct": _find_row(
                poverty_gap, "Brecha porcentual", last=True
            ),
        },
    )
    total = (
        total.merge(indigence, on="periodo", how="left")
        .merge(poverty, on="periodo", how="left")
        .sort_values("periodo")
        .reset_index(drop=True)
    )

    workbook.seek(0)
    regional_poverty = _parse_regional_sheet(
        pd.read_excel(workbook, sheet_name="Cuadro 4.3", header=None),
        "pobreza",
    )
    workbook.seek(0)
    regional_indigence = _parse_regional_sheet(
        pd.read_excel(workbook, sheet_name="Cuadro 4.4", header=None),
        "indigencia",
    )
    regional = (
        regional_poverty.merge(
            regional_indigence,
            on=["periodo", "region"],
            how="outer",
        )
        .sort_values(["periodo", "region"])
        .reset_index(drop=True)
    )

    if total.empty or regional.empty:
        raise ValueError("INDEC poverty workbook has an unexpected layout")
    return total, regional


def candidate_urls(today: date | None = None) -> list[str]:
    today = today or date.today()
    override = os.getenv("POVERTY_WORKBOOK_URL")
    if override:
        return [override]
    candidates = []
    for year in (today.year, today.year - 1):
        for month in (9, 3):
            if (year, month) <= (today.year, today.month):
                candidates.append(
                    f"{SOURCE_DIRECTORY}/cuadros_informe_pobreza_{month:02d}_{year % 100:02d}.xls"
                )
    return candidates


def fetch_poverty(session: Any = requests) -> tuple[pd.DataFrame, pd.DataFrame]:
    errors = []
    for url in candidate_urls():
        try:
            response = session.get(url, timeout=60)
            response.raise_for_status()
            total, regional = parse_workbook(response.content)
            LOGGER.info(
                "Fetched %s poverty periods and %s regional rows through %s",
                len(total), len(regional), total["periodo"].max(),
            )
            return total, regional
        except (requests.RequestException, ValueError) as error:
            errors.append(f"{url}: {error}")
    raise RuntimeError("No current INDEC poverty workbook could be loaded: " + " | ".join(errors))


def _upsert(db: DoltDBManager, table: str, rows: pd.DataFrame, columns: list[str]) -> int:
    all_columns = ["periodo", *columns]
    placeholders = ", ".join(["%s"] * len(all_columns))
    updates = ", ".join(f"{column}=VALUES({column})" for column in columns)
    sql = (
        f"INSERT INTO {table} ({', '.join(all_columns)}) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )
    affected = 0
    for row in rows[all_columns].itertuples(index=False, name=None):
        clean = tuple(None if pd.isna(value) else value for value in row)
        affected += db.query(sql, clean)[0]["affected_rows"]
    return affected


def remove_legacy_semester_start_rows(db: DoltDBManager) -> None:
    """Remove observations stored with the former semester-start convention."""
    affected = 0
    for table in (TABLE_NAME, REGIONAL_TABLE_NAME):
        result = db.query(
            f"DELETE FROM {table} "
            "WHERE (MONTH(periodo) = 1 OR MONTH(periodo) = 7) "
            "AND DAY(periodo) = 1"
        )
        affected += result[0]["affected_rows"]
    if affected:
        LOGGER.info("Removed %s legacy semester-start poverty rows", affected)


def upsert_poverty(
    db: DoltDBManager,
    total: pd.DataFrame,
    regional: pd.DataFrame,
) -> None:
    total_affected = _upsert(db, TABLE_NAME, total, TOTAL_COLUMNS)
    regional_affected = _upsert(
        db, REGIONAL_TABLE_NAME, regional, REGIONAL_COLUMNS
    )
    LOGGER.info(
        "Stored %s total and %s regional poverty rows; Dolt reported %s affected rows",
        len(total), len(regional), total_affected + regional_affected,
    )


def main() -> None:
    db = DoltDBManager()
    try:
        db.connect()
        total, regional = fetch_poverty()
        remove_legacy_semester_start_rows(db)
        upsert_poverty(db, total, regional)
        db.dolt_add(TABLE_NAME)
        db.dolt_add(REGIONAL_TABLE_NAME)
        result = db.dolt_commit(
            f"Update Argentina poverty indicators - {datetime.now():%Y-%m-%d %H:%M:%S}"
        )
        LOGGER.info("Dolt commit result: %s", result)
    finally:
        db.disconnect()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
    main()
