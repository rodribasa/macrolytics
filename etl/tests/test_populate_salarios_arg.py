import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pandas as pd

ETL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ETL_DIR))

import populate_salarios_arg as salarios


class SalariosETLTest(unittest.TestCase):
    def test_fetch_salarios_parses_decimal_comma_and_missing_values(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.content = (
            "periodo;IS_sector_privado_registrado;IS_sector_publico;"
            "IS_total_registrado;IS_sector_no_registrado;IS_indice_total\n"
            "1/9/2016;96,63;99,46;97,69;NA;NA\n"
            "1/10/2016;100;100;100;100;100\n"
            "1/11/2016;101,8;101,22;101,58;100,73;101,41\n"
        ).encode("utf-8")
        session = Mock()
        session.get.return_value = response

        result = salarios.fetch_salarios(session=session)

        self.assertEqual(result.iloc[0]["periodo"], date(2016, 9, 1))
        self.assertEqual(result.iloc[2]["indice_total"], 101.41)
        self.assertTrue(
            pd.isna(result.iloc[0]["indice_privado_no_registrado"])
        )
        session.get.assert_called_once_with(salarios.SOURCE_URL, timeout=45)

    def test_fetch_salarios_rejects_an_unexpected_source_schema(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.content = b"periodo;otra_columna\n1/10/2016;100\n"
        session = Mock()
        session.get.return_value = response

        with self.assertRaisesRegex(ValueError, "missing columns"):
            salarios.fetch_salarios(session=session)

    def test_upsert_preserves_missing_values_as_null(self):
        db = Mock()
        db.query.return_value = [{"affected_rows": 1}]
        dataset = pd.DataFrame([{
            "periodo": date(2015, 10, 1),
            "indice_privado_registrado": 73.97,
            "indice_publico": 75.24,
            "indice_total_registrado": 74.44,
            "indice_privado_no_registrado": float("nan"),
            "indice_total": float("nan"),
        }])

        salarios.upsert_salarios(db, dataset)

        sql, params = db.query.call_args.args
        self.assertIn("ON DUPLICATE KEY UPDATE", sql)
        self.assertEqual(params[0], date(2015, 10, 1))
        self.assertIsNone(params[-1])
        self.assertIsNone(params[-2])


if __name__ == "__main__":
    unittest.main()
