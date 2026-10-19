#!/usr/bin/env python3
"""Load INDEC's monthly basic food and total baskets into Dolt."""

from __future__ import annotations

import logging
from datetime import datetime
from io import BytesIO
from typing import Any

import pandas as pd
import requests

from utils.db_manager import DoltDBManager


LOGGER = logging.getLogger(__name__)
SOURCE_URL = (
    "https://www.indec.gob.ar/ftp/cuadros/sociedad/serie_cba_cbt.xls"
)
TABLE_NAME = "canastas_basicas_argentina"
VALUE_COLUMNS = [
    "cba_adulto_equivalente_ars",
    "inversa_coeficiente_engel",
    "cbt_adulto_equivalente_ars",
    "cba_hogar_1_ars",
    "cba_hogar_2_ars",
    "cba_hogar_3_ars",
    "cbt_hogar_1_ars",
    "cbt_hogar_2_ars",
    "cbt_hogar_3_ars",
]


def _dated_rows(sheet: pd.DataFrame) -> pd.DataFrame:
    periods = sheet.iloc[:, 0].map(
        lambda value: pd.Timestamp(value)
        if isinstance(value, (datetime, pd.Timestamp))
        else pd.NaT
    )
    return sheet.loc[periods.notna()].assign(periodo=periods[periods.notna()].dt.date)


def parse_workbook(content: bytes) -> pd.DataFrame:
    """Parse official adult-equivalent and example-household basket levels."""
    workbook = BytesIO(content)
    levels = _dated_rows(
        pd.read_excel(workbook, sheet_name="CBA-CBT", header=None)
    )

    workbook.seek(0)
    households = _dated_rows(
        pd.read_excel(workbook, sheet_name="Hogares", header=None)
    )

    result = pd.DataFrame({
        "periodo": levels["periodo"],
        "cba_adulto_equivalente_ars": pd.to_numeric(
            levels.iloc[:, 1], errors="coerce"
        ),
        "inversa_coeficiente_engel": pd.to_numeric(
            levels.iloc[:, 2], errors="coerce"
        ),
        "cbt_adulto_equivalente_ars": pd.to_numeric(
            levels.iloc[:, 3], errors="coerce"
        ),
    })
    household_values = pd.DataFrame({
        "periodo": households["periodo"],
        "cba_hogar_1_ars": pd.to_numeric(households.iloc[:, 1], errors="coerce"),
        "cba_hogar_2_ars": pd.to_numeric(households.iloc[:, 2], errors="coerce"),
        "cba_hogar_3_ars": pd.to_numeric(households.iloc[:, 3], errors="coerce"),
        "cbt_hogar_1_ars": pd.to_numeric(households.iloc[:, 5], errors="coerce"),
        "cbt_hogar_2_ars": pd.to_numeric(households.iloc[:, 6], errors="coerce"),
        "cbt_hogar_3_ars": pd.to_numeric(households.iloc[:, 7], errors="coerce"),
    })

    result = (
        result.merge(household_values, on="periodo", how="outer")
        .sort_values("periodo")
        .reset_index(drop=True)
    )
    if result.empty or result[VALUE_COLUMNS[:3]].isna().any().any():
        raise ValueError("INDEC basic-baskets workbook has an unexpected layout")

    return result


def fetch_basic_baskets(session: Any = requests) -> pd.DataFrame:
    response = session.get(SOURCE_URL, timeout=60)
    response.raise_for_status()
    result = parse_workbook(response.content)
    LOGGER.info(
        "Fetched %s basic-basket periods from %s through %s",
        len(result),
        result["periodo"].min(),
        result["periodo"].max(),
    )
    return result


def upsert_basic_baskets(db: DoltDBManager, rows: pd.DataFrame) -> None:
    columns = ["periodo", *VALUE_COLUMNS]
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(
        f"{column}=VALUES({column})" for column in VALUE_COLUMNS
    )
    sql = (
        f"INSERT INTO {TABLE_NAME} ({', '.join(columns)}) "
        f"VALUES ({placeholders}) ON DUPLICATE KEY UPDATE {updates}"
    )
    affected = 0
    for row in rows[columns].itertuples(index=False, name=None):
        clean = tuple(None if pd.isna(value) else value for value in row)
        affected += db.query(sql, clean)[0]["affected_rows"]
    LOGGER.info("Stored %s basket periods; Dolt reported %s affected rows", len(rows), affected)


def main() -> None:
    db = DoltDBManager()
    try:
        db.connect()
        rows = fetch_basic_baskets()
        upsert_basic_baskets(db, rows)
        db.dolt_add(TABLE_NAME)
        result = db.dolt_commit(
            f"Update Argentina basic baskets - {datetime.now():%Y-%m-%d %H:%M:%S}"
        )
        LOGGER.info("Dolt commit result: %s", result)
    finally:
        db.disconnect()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
    main()
