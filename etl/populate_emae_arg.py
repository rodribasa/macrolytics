#!/usr/bin/env python3
"""
Fetch Argentina's monthly EMAE series from INDEC and Datos Argentina.

Source: INDEC, also republished by Datos Argentina. Indices keep base 2004=100.
Monthly periods use the first day of the reference month in both sources.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime
from decimal import Decimal
from io import BytesIO
import math
import unicodedata

import pandas as pd
import requests

sys.path.insert(0, os.path.dirname(__file__))

from utils.db_manager import DoltDBManager


LOGGER = logging.getLogger(__name__)

API_URL = "https://apis.datos.gob.ar/series/api/series"
DEFAULT_LAST_PERIODS = 5
INDEC_URL = "https://www.indec.gob.ar/ftp/cuadros/economia/sh_emae_{}_base2004.xls"
MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()

# Database column -> Datos Argentina series ID.
EMAE_SERIES = {
     # EMAE general
    "indice": "143.3_NO_PR_2004_A_21",
    "indice_desestacionalizado": "143.3_NO_PR_2004_A_31",
    "indice_tendencia_ciclo": "143.3_NO_PR_2004_A_28",

    # Apertura sectorial
    "agricultura_ganaderia_caza_silvicultura": "11.3_ISOM_2004_M_39",
    "pesca": "11.3_VIPAA_2004_M_5",
    "explotacion_minas_canteras": "11.3_ISD_2004_M_26",
    "industria_manufacturera": "11.3_VMASD_2004_M_23",
    "electricidad_gas_agua": "11.3_ITC_2004_M_21",
    "construccion": "11.3_VMATC_2004_M_12",
    "comercio_mayorista_minorista_reparaciones": "11.3_AGCS_2004_M_41",
    "hoteles_restaurantes": "11.3_P_2004_M_20",
    "transporte_comunicaciones": "11.3_EMC_2004_M_25",
    "intermediacion_financiera": "11.3_IM_2004_M_25",
    "actividades_inmobiliarias_empresariales_alquiler": "11.3_SEGA_2004_M_48",
    "administracion_publica_defensa_seguridad_social": "11.3_C_2004_M_60",
    "ensenanza": "11.3_CMMR_2004_M_10",
    "servicios_sociales_salud": "11.3_HR_2004_M_24",
    "otras_actividades_servicios_comunitarios": "11.3_TAC_2004_M_60",
    "impuestos_netos_subsidios": "11.3_IF_2004_M_25",
}


def fetch_datos_emae(last_periods: int = DEFAULT_LAST_PERIODS) -> pd.DataFrame:
    """Fetch the latest monthly EMAE observations."""
    if last_periods <= 0:
        raise ValueError("last_periods must be greater than zero")

    response = requests.get(
        API_URL,
        params={
            "ids": ",".join(EMAE_SERIES.values()),
            "last": last_periods,
            "metadata": "none",
        },
        timeout=45,
    )
    response.raise_for_status()

    data = response.json().get("data", [])
    if not data:
        raise RuntimeError("Datos Argentina returned no EMAE observations")

    emae = pd.DataFrame(data, columns=["periodo", *EMAE_SERIES])
    emae["periodo"] = pd.to_datetime(emae["periodo"], errors="raise").dt.date
    emae = emae.sort_values("periodo").reset_index(drop=True)

    LOGGER.info(
        "Fetched %s EMAE periods from %s through %s",
        len(emae),
        emae["periodo"].min(),
        emae["periodo"].max(),
    )

    return emae


def normalize_label(value):
    text = unicodedata.normalize("NFKD", str(value))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).lower().split())


def validate_frame(frame):
    if frame.empty or frame["periodo"].duplicated().any():
        raise ValueError("EMAE source has no observations or duplicate periods")
    if any(period.day != 1 for period in frame["periodo"]):
        raise ValueError("EMAE periods must be the first day of each month")
    for column in frame.columns.drop("periodo"):
        frame[column] = pd.to_numeric(frame[column], errors="raise")
        if any(not math.isfinite(value) or abs(value) >= 100000000
               for value in frame[column].dropna()):
            raise ValueError(f"Invalid EMAE values in {column}")
    return frame


def parse_indec_table(raw, headers):
    """Read fixed official index headers, never percentage-variation columns."""
    header_rows = raw.index[raw.iloc[:, 0].map(normalize_label) == "periodo"]
    if len(header_rows) != 1 or "base 2004=100" not in normalize_label(raw.iloc[0, 0]):
        raise ValueError("Unexpected INDEC EMAE index table")
    header_row = header_rows[0]
    labels = raw.loc[header_row].map(normalize_label)
    positions = {}
    for column, header in headers.items():
        matches = labels.index[labels == normalize_label(header)]
        if len(matches) != 1:
            raise ValueError(f"Missing or duplicate INDEC EMAE header: {header}")
        positions[column] = matches[0]
    year = None
    rows = []
    for values in raw.loc[header_row + 1:].itertuples(index=False, name=None):
        month = normalize_label(values[1])
        if month not in MONTHS:
            continue
        if pd.notna(values[0]):
            year = int(values[0])
        if year is None:
            raise ValueError("INDEC EMAE month has no year")
        rows.append({
            "periodo": datetime(year, MONTHS.index(month) + 1, 1).date(),
            **{column: values[position] for column, position in positions.items()},
        })
    return validate_frame(pd.DataFrame(rows))


INDEC_GENERAL_HEADERS = {
    "indice": "Índice Serie Original 2004=100",
    "indice_desestacionalizado": "Índice Serie Desestacionalizada 2004=100",
    "indice_tendencia_ciclo": "Índice Serie Tendencia-Ciclo 2004=100",
}
INDEC_SECTOR_HEADERS = dict(zip(list(EMAE_SERIES)[3:], [
    "A - Agricultura, ganadería, caza y silvicultura",
    "B - Pesca", "C - Explotación de minas y canteras",
    "D - Industria manufacturera", "E - Electricidad, gas y agua",
    "F - Construcción", "G - Comercio mayorista, minorista y reparaciones",
    "H - Hoteles y restaurantes", "I - Transporte y comunicaciones",
    "J - Intermediación financiera",
    "K - Actividades inmobiliarias, empresariales y de alquiler",
    "L - Administración pública y defensa; planes de seguridad social de afiliación obligatoria",
    "M - Enseñanza", "N - Servicios sociales y de salud",
    "O - Otras actividades de servicios comunitarios, sociales y personales",
    "Impuestos netos de subsidios",
]))


def fetch_indec_emae(last_periods=DEFAULT_LAST_PERIODS):
    frames = []
    for resource, sheet, headers in [
        ("mensual", "Tabla", INDEC_GENERAL_HEADERS),
        ("actividad", "Tabla Letras", INDEC_SECTOR_HEADERS),
    ]:
        response = requests.get(INDEC_URL.format(resource), timeout=45)
        response.raise_for_status()
        raw = pd.read_excel(BytesIO(response.content), sheet_name=sheet, header=None)
        frames.append(parse_indec_table(raw, headers))
    return (
        frames[0].merge(frames[1], on="periodo", how="outer", validate="one_to_one")
        .sort_values("periodo")
        .tail(last_periods)
    )


def fetch_emae(last_periods=DEFAULT_LAST_PERIODS):
    """Consult both sources; the source with the latest period wins revisions."""
    if last_periods <= 0:
        raise ValueError("last_periods must be greater than zero")
    sources = []
    for name, fetch in [("Datos Argentina", fetch_datos_emae), ("INDEC", fetch_indec_emae)]:
        try:
            frame = validate_frame(fetch(last_periods)).set_index("periodo")
        except requests.RequestException as exc:
            LOGGER.warning("%s EMAE unavailable: %s", name, exc)
            continue
        LOGGER.info("%s EMAE latest period: %s", name, frame.index.max())
        sources.append((frame.index.max(), frame))
    if not sources:
        raise RuntimeError("Neither EMAE source is available")
    sources.sort(key=lambda item: item[0])
    result = sources[0][1]
    for _, frame in sources[1:]:
        result = frame.combine_first(result)
    return result.sort_index().tail(last_periods).reset_index()


def upsert_emae(db: DoltDBManager, emae: pd.DataFrame) -> None:
    """Insert new EMAE rows and update revised values."""
    if emae.empty:
        return

    value_columns = list(EMAE_SERIES)
    columns = ["periodo", *value_columns]
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(
        f"{column}=COALESCE(VALUES({column}), {column})"
        for column in value_columns
    )

    sql = (
        f"INSERT INTO emae ({', '.join(columns)}) "
        f"VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )

    for row in emae[columns].itertuples(index=False, name=None):
        values = (row[0], *(
            None if pd.isna(value)
            else Decimal(str(value)).quantize(Decimal("0.0001"))
            for value in row[1:]
        ))
        db.query(sql, values)


def validate_database(db):
    """Check the existing destination without changing its schema or pending work."""
    schema = {row["Field"]: row for row in db.query("SHOW COLUMNS FROM emae")}
    expected = {
        "periodo": "date",
        **{column: "decimal(12,4)" for column in EMAE_SERIES},
    }
    for column, sql_type in expected.items():
        if column not in schema or schema[column]["Type"].lower() != sql_type:
            raise ValueError(f"Incompatible emae schema: {column} must be {sql_type}")
    if [name for name, row in schema.items() if row["Key"] == "PRI"] != ["periodo"]:
        raise ValueError("Incompatible emae schema: primary key must be periodo")
    if any(row["is_merging"] for row in db.query("SELECT is_merging FROM dolt_merge_status")):
        raise RuntimeError("Dolt has a pending merge; resolve it before running the ETL")
    if db.query("SELECT table_name, status FROM dolt_status"):
        raise RuntimeError("Dolt has uncommitted changes; leave a clean database first")


def main() -> None:
    """Fetch EMAE data, store it and create a Dolt commit."""
    last_periods = int(
        os.getenv("EMAE_LAST_PERIODS", DEFAULT_LAST_PERIODS)
    )

    db = DoltDBManager()

    try:
        db.connect()

        validate_database(db)

        emae = fetch_emae(last_periods)
        latest = db.query("SELECT MAX(periodo) AS latest FROM emae")[0]["latest"]
        if latest and emae["periodo"].max() < pd.Timestamp(latest).date():
            LOGGER.warning("EMAE sources are older than stored data; skipping stale revisions")
            return
        with db.transaction():
            upsert_emae(db, emae)

        db.dolt_add("emae")
        result = db.dolt_commit(
            f"Update Argentina EMAE data - {datetime.now():%Y-%m-%d %H:%M:%S}"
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
