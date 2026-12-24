import sys
import unittest
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

from openpyxl import Workbook

ETL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ETL_DIR))

import populate_financial_sector_arg as financial


class FinancialSectorETLTest(unittest.TestCase):
    def schema_db(self):
        db = Mock()
        def query(sql):
            if sql == "SHOW TABLES":
                return [{"Tables": table} for table in financial.TABLE_COLUMNS]
            table = sql.split()[-1]
            return [
                {"Field": column, "Type": sql_type,
                 "Key": "PRI" if column == "periodo" else "",
                 "Null": "NO" if column == "periodo" else "YES",
                 "Default": None, "Extra": ""}
                for column, sql_type in financial.TABLE_COLUMNS[table].items()
            ]
        db.query.side_effect = query
        return db

    def test_schema_validation_is_read_only(self):
        db = self.schema_db()
        financial.validate_schema(db)
        self.assertTrue(all(call.args[0].startswith("SHOW ") for call in db.query.call_args_list))

    def test_missing_column_fails_before_any_write(self):
        db = self.schema_db()
        query = db.query.side_effect
        db.query.side_effect = lambda sql: [
            row for row in query(sql)
            if row.get("Field") != "creditos_sector_privado_millones_ars"
        ]
        with self.assertRaisesRegex(ValueError, "missing columns: creditos_sector_privado_millones_ars"):
            financial.validate_schema(db)
        self.assertTrue(all(call.args[0].startswith("SHOW ") for call in db.query.call_args_list))

    def test_schema_rejects_an_incompatible_primary_key(self):
        db = self.schema_db()
        query = db.query.side_effect
        def wrong_key(sql):
            rows = query(sql)
            for row in rows:
                if row.get("Field") == "periodo":
                    row["Key"] = ""
            return rows
        db.query.side_effect = wrong_key
        with self.assertRaisesRegex(ValueError, "primary key must be periodo only"):
            financial.validate_schema(db)

    def test_pending_merge_and_uncommitted_work_are_rejected(self):
        db = Mock()
        db.query.return_value = [{"is_merging": 1}]
        with self.assertRaisesRegex(RuntimeError, "pending merge"):
            financial.require_clean_database(db)
        db.query.side_effect = [[{"is_merging": 0}], [{"table_name": "fiscal_argentina", "status": "modified"}]]
        with self.assertRaisesRegex(RuntimeError, "fiscal_argentina"):
            financial.require_clean_database(db)

    def test_connection_uses_configured_password_on_socket_and_tcp(self):
        for socket_fails in (False, True):
            with self.subTest(socket_fails=socket_fails):
                db = financial.DoltDBManager("mysql://user:configured-password@localhost:3306/test")
                connection = Mock()
                responses = [OSError("socket unavailable"), connection] if socket_fails else [connection]
                with patch("utils.db_manager.pymysql.connect", side_effect=responses) as connect:
                    db.connect()
                self.assertEqual(connect.call_count, 2 if socket_fails else 1)
                for call in connect.call_args_list:
                    self.assertEqual(call.kwargs["password"], "configured-password")

    def test_transaction_does_not_commit_each_row(self):
        db = financial.DoltDBManager("mysql://user:@localhost:3306/test")
        db.connection = Mock()
        db.connection.cursor.return_value.rowcount = 1
        with db.transaction():
            db.query("INSERT INTO sample VALUES (1)")
            db.query("INSERT INTO sample VALUES (2)")
            db.connection.commit.assert_not_called()
        db.connection.begin.assert_called_once()
        db.connection.commit.assert_called_once()
        db.connection.rollback.assert_not_called()

    def test_transaction_rolls_back_the_whole_load(self):
        db = financial.DoltDBManager("mysql://user:@localhost:3306/test")
        db.connection = Mock()
        cursor = db.connection.cursor.return_value
        cursor.rowcount = 1
        cursor.execute.side_effect = [None, RuntimeError("load failed")]
        with self.assertRaisesRegex(RuntimeError, "load failed"):
            with db.transaction():
                db.query("INSERT INTO sample VALUES (1)")
                db.query("INSERT INTO sample VALUES (2)")
        db.connection.commit.assert_not_called()
        db.connection.rollback.assert_called_once()
        self.assertFalse(db._in_transaction)

    def test_missing_values_do_not_overwrite_existing_observations(self):
        db = Mock()
        financial.upsert_supplemental_rows(
            db, [{"periodo": date(2026, 8, 1), "morosidad_empresas_porcentaje": None}],
            ("morosidad_empresas_porcentaje",), "credit quality",
        )
        sql, values = db.query.call_args.args
        self.assertIn("COALESCE(VALUES(morosidad_empresas_porcentaje), morosidad_empresas_porcentaje)", sql)
        self.assertIsNone(values[1])

    def test_rows_reject_duplicate_dates_nan_and_overflow(self):
        column = "morosidad_sector_privado_porcentaje"
        for rows in (
            [{"periodo": date(2026, 8, 1)}, {"periodo": date(2026, 8, 1)}],
            [{"periodo": date(2026, 8, 1), column: Decimal("NaN")}],
            [{"periodo": date(2026, 8, 1), column: Decimal("1000000")}],
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                financial.validate_rows(rows, financial.TABLE_COLUMNS[financial.TABLE_NAME], "test")

    def test_empty_source_value_is_not_zero(self):
        with self.assertRaises(ValueError):
            financial.parse_localized_decimal("")

    def test_source_failure_does_not_start_writing(self):
        db = Mock()
        with patch.object(financial, "DoltDBManager", return_value=db), \
             patch.object(financial, "validate_schema"), \
             patch.object(financial, "require_clean_database"), \
             patch.object(financial, "needs_daily_backfill", return_value=True), \
             patch.object(financial, "fetch_financial_sector", return_value=[]), \
             patch.object(financial, "get_supplemental_start_date", return_value=date(2017, 1, 1)), \
             patch.object(financial, "fetch_reserve_liquidity", side_effect=ValueError("source unavailable")):
            with self.assertRaisesRegex(ValueError, "source unavailable"):
                financial.main()
        db.transaction.assert_not_called()
        db.dolt_commit.assert_not_called()
        db.disconnect.assert_called_once()

    def test_fetch_series_parses_bcra_response(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "status": 200,
            "metadata": {"resultset": {"count": 2}},
            "results": [{
                "idVariable": 1,
                "detalle": [
                    {"fecha": "2026-08-15", "valor": 41234.5},
                    {"fecha": "2026-08-14", "valor": 41000},
                ],
            }],
        }
        session = Mock()
        session.get.return_value = response

        result = financial.fetch_series(
            1,
            date(2026, 8, 1),
            date(2026, 8, 17),
            session=session,
        )

        self.assertEqual(
            result[date(2026, 8, 15)],
            Decimal("41234.5"),
        )
        session.get.assert_called_once()

    def test_parse_localized_decimal_accepts_both_bcra_formats(self):
        self.assertEqual(
            financial.parse_localized_decimal("47.599,19"),
            Decimal("47599.19"),
        )
        self.assertEqual(
            financial.parse_localized_decimal("46,886.71"),
            Decimal("46886.71"),
        )

    def test_fetch_financial_sector_outer_joins_dates(self):
        series = {
            1: {date(2026, 8, 14): Decimal("41000")},
            78: {date(2026, 8, 14): Decimal("100")},
            109: {date(2026, 8, 15): Decimal("500000")},
            7: {date(2026, 8, 14): Decimal("35.5")},
            44: {date(2026, 8, 14): Decimal("37.5")},
        }

        original = financial.fetch_series
        financial.fetch_series = lambda series_id, *args, **kwargs: series.get(
            series_id,
            {},
        )
        try:
            rows = financial.fetch_financial_sector(
                date(2026, 8, 14),
                date(2026, 8, 15),
            )
        finally:
            financial.fetch_series = original

        self.assertEqual([row["periodo"] for row in rows], [
            date(2026, 8, 14),
            date(2026, 8, 15),
        ])
        self.assertIsNone(rows[0]["m2_millones_ars"])
        self.assertIsNone(rows[1]["badlar_bancos_privados_tna"])

    def test_fetch_monthly_balance_converts_thousands_to_millions(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.text = (
            "86;31/07/2026;58612001168.6986\n"
            "94;31/07/2026;2799021279\n"
            "9999;31/07/2026;123\n"
        )
        session = Mock()
        session.get.return_value = response

        rows = financial.fetch_monthly_balance(
            date(2026, 1, 1),
            session=session,
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]["activos_externos_netos_millones_ars"],
            Decimal("58612001.1686986"),
        )
        self.assertEqual(
            rows[0]["adelantos_transitorios_millones_ars"],
            Decimal("2799021.279"),
        )

    def test_fetch_credit_quality_reads_official_workbook_columns(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "8"
        sheet.append(["Informe sobre Bancos", None, None, None, None, None, None, None])
        sheet.append([None, "Sector privado / Private sector", None, None, None, "Familias / Households", None, None])
        sheet.append([
            "Fecha",
            "Var. % mensual del saldo real total",
            "Var. % mensual del saldo real irregular",
            "Ratio de Irregularidad (eje der.)",
            None,
            "Var. % mensual del saldo real total",
            "Var. % mensual del saldo real irregular",
            "Ratio de Irregularidad (eje der.)",
        ])
        sheet.append([
            datetime(2026, 6, 1),
            2.63,
            1.70,
            7.63,
            None,
            0.85,
            0.65,
            12.77,
        ])
        content = BytesIO()
        workbook.save(content)

        original = financial._latest_bank_report_workbook
        financial._latest_bank_report_workbook = lambda **kwargs: content.getvalue()
        try:
            rows = financial.fetch_credit_quality(date(2026, 1, 1))
        finally:
            financial._latest_bank_report_workbook = original

        self.assertEqual(rows[0]["periodo"], date(2026, 6, 1))
        self.assertEqual(
            rows[0]["morosidad_sector_privado_porcentaje"],
            Decimal("7.63"),
        )
        self.assertIsNone(rows[0]["morosidad_empresas_porcentaje"])
        self.assertEqual(
            rows[0]["morosidad_familias_porcentaje"],
            Decimal("12.77"),
        )

    def test_credit_quality_prefers_summary_over_grouped_chart(self):
        workbook = Workbook()
        chart = workbook.active
        chart.append(["Fecha", "Sector privado / Private sector", "Familias / Households"])
        with self.assertRaisesRegex(ValueError, "delinquency sheet"):
            financial._credit_quality_sheet(workbook)

        chart.append([None, "Ratio de Irregularidad (eje der.)", "Ratio de Irregularidad (eje der.)"])
        summary = workbook.create_sheet("12")
        summary.append(["Ratio de irregularidad del crédito al sector privado"])
        summary.append(["Fecha", "Total sector privado", "Empresas", "Familias"])
        self.assertIs(financial._credit_quality_sheet(workbook), summary)

    def test_credit_quality_reads_october_2026_summary(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "7"
        sheet["A2"] = "Ratio de irregularidad del crédito al sector privado"
        sheet["A6"] = "Por grupo de entidades financieras / By group of financial entities"
        sheet["G6"] = "Por segmento / By segment"
        sheet.append([
            "Fecha", "Sistema financiero", "EFB públicas", "EFB privadas nacionales",
            "EFB privadas extranjeras", None, "Empresas", "Familias", "Familias – Personales + TC",
        ])
        sheet.append([datetime(2026, 10, 1), 7.28, 7.62, 7.31, 6.69, None, 3.88, 11.71, 15.0])
        content = BytesIO()
        workbook.save(content)

        with patch.object(financial, "_latest_bank_report_workbook", return_value=content.getvalue()):
            rows = financial.fetch_credit_quality(date(2026, 10, 1))

        self.assertEqual(rows, [{
            "periodo": date(2026, 10, 1),
            "morosidad_sector_privado_porcentaje": Decimal("7.28"),
            "morosidad_empresas_porcentaje": Decimal("3.88"),
            "morosidad_familias_porcentaje": Decimal("11.71"),
        }])

    def test_credit_quality_reads_august_2026_summary_headers(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Informe sobre Bancos - Agosto de 2026"])
        sheet.append(["Ratio de irregularidad del crédito al sector privado"])
        sheet.append([])
        sheet.append(["Private sector non-performing financing ratio"])
        sheet.append([])
        sheet.append([
            "Fecha", "Total sector privado", "Empresas", "Familias",
            "Familias – Personales + TC",
        ])
        sheet.append([
            "Date", "Total private sector", "Companies", "Households",
            "Households – Personal loans + Credit cards",
        ])
        sheet.append([datetime(2026, 8, 1), 7.63, 3.5, 12.77, 15.2])

        self.assertEqual(financial._credit_quality_column_indexes(sheet), {
            "private": 1, "companies": 2, "households": 3,
        })

    def test_bank_report_workbook_falls_back_to_previous_publication(self):
        index_response = Mock()
        index_response.raise_for_status.return_value = None
        index_response.json.return_value = {
            "data": {"publicaciones": [
                {
                    "periodo": "Julio 2026",
                    "url": "https://www.bcra.gob.ar/report/latest/",
                },
                {
                    "periodo": "Junio 2026",
                    "url": "https://www.bcra.gob.ar/report/previous/",
                },
            ]},
        }
        latest_report = Mock()
        latest_report.raise_for_status.return_value = None
        latest_report.text = "<html><body>Publication pending</body></html>"
        previous_report = Mock()
        previous_report.raise_for_status.return_value = None
        previous_report.text = (
            '<a href="/files/informe-bancos-serie-2026-06.xlsx?download=1">'
            "Series</a>"
        )
        workbook_response = Mock()
        workbook_response.raise_for_status.return_value = None
        workbook_response.content = b"xlsx-content"
        session = Mock()
        session.get.side_effect = [
            index_response,
            latest_report,
            previous_report,
            workbook_response,
        ]

        content = financial._latest_bank_report_workbook(session=session)

        self.assertEqual(content, b"xlsx-content")
        session.get.assert_called_with(
            "https://www.bcra.gob.ar/files/"
            "informe-bancos-serie-2026-06.xlsx?download=1",
            timeout=60,
        )

    def test_fetch_reserve_liquidity_filters_and_parses_index(self):
        index_response = Mock()
        index_response.raise_for_status.return_value = None
        index_response.json.return_value = {
            "data": {"items": [
                {"url": "/archivos/temp0626.pdf"},
                {"url": "/archivos/temp1225.pdf"},
            ]},
        }
        pdf_response = Mock()
        pdf_response.raise_for_status.return_value = None
        pdf_response.content = b"pdf"
        session = Mock()
        session.get.side_effect = [index_response, pdf_response]

        original = financial.parse_reserve_liquidity_pdf
        financial.parse_reserve_liquidity_pdf = lambda content: {
            "periodo": date(2026, 6, 30),
            "reservas_netas_liquidez_millones_usd": Decimal("100"),
            "drenajes_netos_corto_plazo_millones_usd": Decimal("50"),
        }
        try:
            rows = financial.fetch_reserve_liquidity(
                date(2026, 1, 1),
                session=session,
            )
        finally:
            financial.parse_reserve_liquidity_pdf = original

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["periodo"], date(2026, 6, 30))

    def test_get_start_date_uses_historical_default_for_empty_table(self):
        db = Mock()
        db.query.return_value = [{"latest_period": None}]

        self.assertEqual(
            financial.get_start_date(db, 30),
            financial.DEFAULT_START_DATE,
        )

    def test_needs_daily_backfill_detects_late_new_series(self):
        db = Mock()
        db.query.return_value = [{
            "c0": date(2026, 7, 1),
            "c1": date(2026, 7, 1),
            "c2": date(2026, 7, 1),
        }]

        self.assertTrue(financial.needs_daily_backfill(db))


if __name__ == "__main__":
    unittest.main()
