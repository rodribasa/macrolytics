import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
from pymysql.converters import escape_item, conversions

ETL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ETL_DIR))

import populate_emae_arg as emae


class EmaeETLTest(unittest.TestCase):
    def test_upsert_converts_missing_values_to_sql_null(self):
        db = Mock()
        row = {
            "periodo": date(2026, 7, 1),
            **{column: 1.0 for column in emae.EMAE_SERIES},
        }
        row["indice_desestacionalizado"] = None
        row["pesca"] = float("nan")
        row["industria_manufacturera"] = 0.0

        frame = pd.DataFrame([row])
        emae.upsert_emae(db, frame[frame.columns[::-1]])

        sql, params = db.query.call_args.args
        self.assertEqual(params[0], row["periodo"])
        self.assertEqual(params[1], 1.0)
        self.assertEqual(params[1 + list(emae.EMAE_SERIES).index(
            "industria_manufacturera"
        )], 0.0)
        for value in params:
            escape_item(value, "utf8mb4", conversions)
        self.assertIn(
            "indice=COALESCE(VALUES(indice), indice)",
            sql,
        )
        self.assertIsNone(
            params[1 + list(emae.EMAE_SERIES).index(
                "indice_desestacionalizado"
            )]
        )
        self.assertIsNone(
            params[1 + list(emae.EMAE_SERIES).index("pesca")]
        )
        self.assertFalse(any(
            isinstance(value, float) and pd.isna(value)
            for value in params
        ))


if __name__ == "__main__":
    unittest.main()
