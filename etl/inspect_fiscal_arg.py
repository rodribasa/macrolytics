#!/usr/bin/env python3
"""
Inspect monthly Argentina fiscal series from Datos Argentina.

The script discovers IMIG series for the Non-Financial National Public Sector
and writes their metadata and recent observations to a text file.

No database writes are performed.

Usage:
  python etl/inspect_fiscal_arg.py
"""

import json
import logging
from pathlib import Path

import requests


LOGGER = logging.getLogger(__name__)

SEARCH_URL = "https://apis.datos.gob.ar/series/api/search/"
SERIES_URL = "https://apis.datos.gob.ar/series/api/series"

OUTPUT_FILE = Path("fiscal_series.txt")

DATASET_TITLE = (
  "Informe Mensual de Ingresos y Gastos "
  "del Sector Público Nacional No Financiero (IMIG)"
)


def search_imig_series(limit=500):
  """
  Fetch series metadata related to the IMIG dataset.
  """
  response = requests.get(
    SEARCH_URL,
    params={
      "q": "IMIG",
      "limit": limit,
    },
    timeout=60,
  )
  response.raise_for_status()

  return response.json().get("data", [])


def filter_monthly_imig_series(results):
  """
  Keep only monthly series belonging to the IMIG dataset.
  """
  series = []

  for result in results:
    field = result.get("field", {})
    dataset = result.get("dataset", {})

    if dataset.get("title") != DATASET_TITLE:
      continue

    if field.get("frequency") != "R/P1M":
      continue

    series.append({
      "id": field.get("id"),
      "title": field.get("title"),
      "description": field.get("description"),
      "units": field.get("units"),
      "start": field.get("time_index_start"),
      "end": field.get("time_index_end"),
    })

  return series


def fetch_latest_values(series_id, last=5):
  """
  Fetch the latest observations for one series.
  """
  response = requests.get(
    SERIES_URL,
    params={
      "ids": series_id,
      "last": last,
      "metadata": "none",
    },
    timeout=30,
  )

  if not response.ok:
    return {
      "error": f"HTTP {response.status_code}",
      "data": [],
    }

  payload = response.json()

  return {
    "error": None,
    "data": payload.get("data", []),
  }


def write_report(series):
  """
  Write discovered metadata and observations to a text file.
  """
  lines = []

  lines.append("ARGENTINA FISCAL SERIES - IMIG")
  lines.append("=" * 80)
  lines.append("")
  lines.append(f"Monthly series found: {len(series)}")
  lines.append("")

  for index, item in enumerate(series, start=1):
    latest = fetch_latest_values(item["id"])

    lines.append("=" * 80)
    lines.append(f"{index}. {item['title']}")
    lines.append("")
    lines.append(f"ID:          {item['id']}")
    lines.append(f"Description: {item['description']}")
    lines.append(f"Units:       {item['units']}")
    lines.append(f"Start:       {item['start']}")
    lines.append(f"End:         {item['end']}")
    lines.append("")

    if latest["error"]:
      lines.append(
        f"Latest observations: ERROR {latest['error']}"
      )
    else:
      lines.append("Latest observations:")

      for observation in latest["data"]:
        lines.append(
          f"  {observation[0]} | {observation[1]}"
        )

    lines.append("")

  OUTPUT_FILE.write_text(
    "\n".join(lines),
    encoding="utf-8",
  )


def main():
  """
  Discover monthly IMIG series and generate the inspection report.
  """
  LOGGER.info("Searching IMIG fiscal series")

  results = search_imig_series()
  series = filter_monthly_imig_series(results)

  if not series:
    raise RuntimeError(
      "No monthly IMIG series were found"
    )

  series.sort(
    key=lambda item: (
      item["description"] or "",
      item["title"] or "",
    )
  )

  LOGGER.info(
    "Found %s monthly IMIG series",
    len(series),
  )

  write_report(series)

  LOGGER.info(
    "Report written to %s",
    OUTPUT_FILE,
  )


if __name__ == "__main__":
  logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s:%(name)s:%(message)s",
  )

  main()