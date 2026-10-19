import sys
import unittest
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pandas as pd

ETL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ETL_DIR))

import populate_basic_baskets_arg as baskets
import populate_poverty_arg as poverty


def workbook_bytes(sheets):
    content = BytesIO()
    with pd.ExcelWriter(content, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, header=False, index=False)
    return content.getvalue()


class BasicBasketsETLTest(unittest.TestCase):
    def test_parse_workbook_reads_levels_and_household_two(self):
        levels = pd.DataFrame([[None] * 4 for _ in range(9)])
        levels.iloc[7] = [datetime(2026, 7, 1), 230000, 2.2, 506000]
        levels.iloc[8] = [datetime(2026, 8, 1), 235000, 2.21, 519000]
        households = pd.DataFrame([[None] * 8 for _ in range(9)])
        households.iloc[7] = [
            datetime(2026, 7, 1), 560000, 710000, 740000,
            None, 1230000, 1560000, 1640000,
        ]
        households.iloc[8] = [
            datetime(2026, 8, 1), 578000, 726000, 764000,
            None, 1278000, 1605000, 1688000,
        ]

        result = baskets.parse_workbook(workbook_bytes({
            "CBA-CBT": levels,
            "Hogares": households,
        }))

        self.assertEqual(list(result["periodo"]), [
            date(2026, 7, 1), date(2026, 8, 1),
        ])
        self.assertEqual(result.iloc[-1]["cbt_hogar_2_ars"], 1605000)

    def test_upsert_uses_all_official_level_columns(self):
        db = Mock()
        db.query.return_value = [{"affected_rows": 1}]
        row = {"periodo": date(2026, 8, 1)}
        row.update({column: 1 for column in baskets.VALUE_COLUMNS})

        baskets.upsert_basic_baskets(db, pd.DataFrame([row]))

        sql, params = db.query.call_args.args
        self.assertIn("ON DUPLICATE KEY UPDATE", sql)
        self.assertEqual(len(params), len(baskets.VALUE_COLUMNS) + 1)


class PovertyETLTest(unittest.TestCase):
    def test_parse_semester_uses_semester_end(self):
        self.assertEqual(
            poverty.parse_semester("1er. semestre 2026*"),
            date(2026, 6, 30),
        )
        self.assertEqual(
            poverty.parse_semester("2° semestre 2025"),
            date(2025, 12, 31),
        )

    def test_parse_workbook_reads_total_gaps_and_regions(self):
        incidence = pd.DataFrame([[None] * 3 for _ in range(11)])
        incidence.iat[2, 1] = "1er. semestre 2026"
        for row, value in {5: 24.4, 6: 32.3, 9: 5.6, 10: 7.5}.items():
            incidence.iat[row, 1] = value

        def gap_sheet(basket_label, basket, income, gap):
            frame = pd.DataFrame([[None] * 3 for _ in range(26)])
            frame.iat[17, 2] = "1er. semestre 2026"
            frame.iat[22, 0] = basket_label
            frame.iat[22, 2] = basket
            frame.iat[23, 0] = "Ingreso total familiar promedio"
            frame.iat[23, 2] = income
            frame.iat[25, 0] = "Brecha porcentual"
            frame.iat[25, 2] = gap
            return frame

        def regional_sheet(prefix_values):
            frame = pd.DataFrame([[None] * 5 for _ in range(12)])
            frame.iat[2, 1] = "1 semestre 2026"
            for row, region in enumerate(poverty.REGIONS, start=6):
                frame.iat[row, 0] = region
                frame.iat[row, 1] = prefix_values[0] + row
                frame.iat[row, 3] = prefix_values[1] + row
            return frame

        content = workbook_bytes({
            "Cuadro 1": incidence,
            "Cuadro 2.1": gap_sheet(
                "Canasta Básica Alimentaria promedio", 669098, 442443, 33.9,
            ),
            "Cuadro 2.2": gap_sheet(
                "Canasta Básica Total promedio", 1440395, 922755, 35.9,
            ),
            "Cuadro 4.3": regional_sheet((10, 20)),
            "Cuadro 4.4": regional_sheet((1, 2)),
        })

        total, regional = poverty.parse_workbook(content)

        self.assertEqual(total.iloc[0]["pobreza_personas_pct"], 32.3)
        self.assertEqual(total.iloc[0]["brecha_pobreza_pct"], 35.9)
        self.assertEqual(len(regional), 6)
        self.assertTrue(regional["indigencia_personas_pct"].notna().all())

    def test_candidate_urls_prefers_latest_scheduled_release(self):
        urls = poverty.candidate_urls(date(2026, 9, 30))
        self.assertTrue(urls[0].endswith("_09_26.xls"))

    def test_removes_only_legacy_semester_start_rows(self):
        db = Mock()
        db.query.return_value = [{"affected_rows": 0}]

        poverty.remove_legacy_semester_start_rows(db)

        self.assertEqual(db.query.call_count, 2)
        for call in db.query.call_args_list:
            sql = call.args[0]
            self.assertIn("MONTH(periodo) = 1", sql)
            self.assertIn("MONTH(periodo) = 7", sql)
            self.assertIn("DAY(periodo) = 1", sql)


if __name__ == "__main__":
    unittest.main()
