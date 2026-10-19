#!/usr/bin/env python3
"""Fetch INDEC's monthly wage indices and store them in Dolt."""

from __future__ import annotations

import logging
from datetime import date, datetime
from io import BytesIO
from typing import Any

import pandas as pd
import requests

from utils.db_manager import DoltDBManager


LOGGER = logging.getLogger(__name__)

SOURCE_URL = (
    "https://www.indec.gob.ar/ftp/cuadros/sociedad/indice_salarios.csv"
)
TABLE_NAME = "salarios_argentina"

# Dolt column -> official INDEC CSV column.
SOURCE_COLUMNS = {
    "indice_privado_registrado": "IS_sector_privado_registrado",
    "indice_publico": "IS_sector_publico",
    "indice_total_registrado": "IS_total_registrado",
    "indice_privado_no_registrado": "IS_sector_no_registrado",
    "indice_total": "IS_indice_total",
}

def fetch_salarios(
    session: Any = requests,
) -> pd.DataFrame:
    """Download and normalize the complete official INDEC wage history."""
    response = session.get(SOURCE_URL, timeout=45)
    response.raise_for_status()

    source = pd.read_csv(
        BytesIO(response.content),
        sep=";",
        decimal=",",
        na_values=["NA"],
    )

    required_columns = {"periodo", *SOURCE_COLUMNS.values()}
    missing_columns = required_columns - set(source.columns)
    if missing_columns:
        raise ValueError(
            "INDEC wage CSV is missing columns: "
            + ", ".join(sorted(missing_columns))
        )

    salarios = source[["periodo", *SOURCE_COLUMNS.values()]].rename(
        columns={
            source_column: database_column
            for database_column, source_column in SOURCE_COLUMNS.items()
        }
    )
    salarios["periodo"] = pd.to_datetime(
        salarios["periodo"],
        format="%d/%m/%Y",
        errors="raise",
    ).dt.date

    for column in SOURCE_COLUMNS:
        salarios[column] = pd.to_numeric(
            salarios[column],
            errors="coerce",
        )

    salarios = (
        salarios
        .drop_duplicates(subset=["periodo"], keep="last")
        .sort_values("periodo")
        .reset_index(drop=True)
    )

    base_row = salarios.loc[
        salarios["periodo"] == date(2016, 10, 1)
    ]
    if base_row.empty or any(
        base_row.iloc[0][column] != 100
        for column in SOURCE_COLUMNS
    ):
        raise ValueError(
            "INDEC wage CSV no longer matches the expected October 2016 base"
        )

    LOGGER.info(
        "Fetched %s wage periods from %s through %s",
        len(salarios),
        salarios["periodo"].min(),
        salarios["periodo"].max(),
    )

    return salarios


def _database_value(value: Any) -> Any:
    return None if pd.isna(value) else value


def upsert_salarios(
    db: DoltDBManager,
    salarios: pd.DataFrame,
) -> None:
    """Insert new observations and update revisions published by INDEC."""
    if salarios.empty:
        LOGGER.info("No wage observations to store")
        return

    value_columns = list(SOURCE_COLUMNS)
    columns = ["periodo", *value_columns]
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(
        f"{column}=VALUES({column})"
        for column in value_columns
    )
    sql = (
        f"INSERT INTO {TABLE_NAME} ({', '.join(columns)}) "
        f"VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )

    affected_rows = 0
    for row in salarios[columns].itertuples(index=False, name=None):
        result = db.query(
            sql,
            tuple(_database_value(value) for value in row),
        )
        affected_rows += result[0]["affected_rows"]

    LOGGER.info(
        "Stored %s wage periods; Dolt reported %s affected rows",
        len(salarios),
        affected_rows,
    )


def main() -> None:
    """Fetch, persist and commit the official wage-index dataset."""
    db = DoltDBManager()

    try:
        db.connect()
        salarios = fetch_salarios()
        upsert_salarios(db, salarios)

        db.dolt_add(TABLE_NAME)
        result = db.dolt_commit(
            "Update Argentina wage indices - "
            f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        LOGGER.info("Dolt commit result: %s", result)
    finally:
        db.disconnect()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s:%(name)s:%(message)s",
    )
    main()
