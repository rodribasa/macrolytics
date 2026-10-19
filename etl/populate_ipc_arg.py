#!/usr/bin/env python3
"""Load the next missing month of national CPI indices from INDEC into Dolt."""

from datetime import date, datetime
from zoneinfo import ZoneInfo
from io import BytesIO
import logging

import pandas as pd
import requests

from utils.db_manager import DoltDBManager
from utils.utils import fetch_dolthub_data

LOGGER = logging.getLogger(__name__)
CSV_URL = "https://www.indec.gob.ar/ftp/cuadros/economia/serie_ipc_divisiones.csv"

# Database column -> official INDEC series code.
IPC_SERIES = {
    "nivel_general": "0",
    "alimentos_bebidas_no_alcoholicas": "01",
    "bebidas_alcoholicas_tabaco": "02",
    "prendas_vestir_calzado": "03",
    "vivienda_agua_electricidad_gas_combustibles": "04",
    "equipamiento_mantenimiento_hogar": "05",
    "salud": "06",
    "transporte": "07",
    "comunicacion": "08",
    "recreacion_cultura": "09",
    "educacion": "10",
    "restaurantes_hoteles": "11",
    "bienes_servicios_varios": "12",
    "estacional": "Estacional",
    "nucleo": "Núcleo",
    "regulados": "Regulados",
    "bienes": "B",
    "servicios": "S",
}


def parse_ipc(content: bytes, period: date) -> pd.DataFrame:
    """Select the requested month's 18 national index levels."""
    table = pd.read_csv(
        BytesIO(content), sep=";", decimal=",", encoding="latin1",
        dtype={"Codigo": str},
    )
    rows = table.loc[
        (table["Region"] == "Nacional") & (table["Periodo"] == int(period.strftime("%Y%m")))
    ]
    if rows.empty:
        LOGGER.info("INDEC has not published national IPC for %s yet", period)
        return pd.DataFrame()
    values = rows.set_index("Codigo")["Indice_IPC"]
    if not values.index.is_unique:
        raise ValueError(f"Duplicate IPC series for {period}")
    values = pd.to_numeric(values.reindex(IPC_SERIES.values()), errors="raise")
    if values.isna().any():
        raise ValueError(f"Incomplete IPC series for {period}")
    return pd.DataFrame([[period, *values]], columns=["fecha", *IPC_SERIES])


def fetch_ipc(period: date) -> pd.DataFrame:
    """Download INDEC's historical CSV and select one observation period."""
    LOGGER.info("Fetching IPC for %s: %s", period, CSV_URL)
    response = requests.get(CSV_URL, timeout=45)
    if response.status_code == 404:
        LOGGER.info("INDEC IPC CSV is not available")
        return pd.DataFrame()
    response.raise_for_status()
    # INDEC also serves its missing-file page with HTTP 200.
    if b'value="Error/Default"' in response.content:
        LOGGER.info("INDEC IPC CSV is not available")
        return pd.DataFrame()
    return parse_ipc(response.content, period)


def upsert_ipc(db: DoltDBManager, ipc: pd.DataFrame) -> None:
    """
    Insert new IPC rows and update existing rows when published values change.
    """
    if ipc.empty:
        raise RuntimeError("No usable IPC observations to store")

    value_columns = list(IPC_SERIES)
    columns = ["fecha", *value_columns]
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(
        f"{column}=COALESCE(VALUES({column}), {column})"
        for column in value_columns
    )

    sql = (
        f"INSERT INTO ipc_argentina ({', '.join(columns)}) "
        f"VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )

    affected_rows = 0

    for row in ipc[columns].itertuples(index=False, name=None):
        # PyMySQL cannot serialize pandas NaN. NULL represents an unpublished
        # value on insert; COALESCE preserves existing values on update.
        values = tuple(None if pd.isna(value) else value for value in row)
        result = db.query(sql, values)
        affected_rows += result[0]["affected_rows"]

    LOGGER.info(
        "Stored %s IPC periods; Dolt reported %s affected rows",
        len(ipc),
        affected_rows,
    )


def main() -> None:
    """Load one month after the latest IPC observation published on DoltHub."""
    latest = fetch_dolthub_data("SELECT MAX(fecha) AS DATE FROM ipc_argentina")
    last_date = latest.iloc[0]["DATE"]
    if pd.isna(last_date):
        raise RuntimeError("IPC table is empty; an initial historical load is required")
    period = (pd.Timestamp(last_date) + pd.offsets.MonthBegin()).date()
    current_month = datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date().replace(day=1)
    if period >= current_month:
        LOGGER.info("IPC is up to date through the last completed month")
        return
    ipc = fetch_ipc(period)
    if ipc.empty:
        return

    db = DoltDBManager()
    try:
        db.connect()
        upsert_ipc(db, ipc)
        db.dolt_add("ipc_argentina")
        result = db.dolt_commit(f"Update Argentina IPC data - {period:%Y-%m}")
        LOGGER.info("Dolt commit result: %s", result)
    finally:
        db.disconnect()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
    main()
