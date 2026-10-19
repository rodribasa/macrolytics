import sys
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import populate_ipc_arg as ipc


def csv_data(missing=False, duplicate=False):
    rows = [
        {"Codigo": code, "Region": "Nacional", "Periodo": 202609, "Indice_IPC": value}
        for code, value in zip(ipc.IPC_SERIES.values(), [0, *range(201, 218)])
    ]
    if missing:
        rows.pop()
    if duplicate:
        rows.append(rows[0].copy())
    rows += [
        {"Codigo": "0", "Region": "GBA", "Periodo": 202609, "Indice_IPC": 999},
        {"Codigo": "0", "Region": "Nacional", "Periodo": 202608, "Indice_IPC": 100},
    ]
    return pd.DataFrame(rows).to_csv(index=False, sep=';', decimal=',').encode('latin1')


class IPCETLTest(unittest.TestCase):
    def setUp(self):
        clock = patch.object(ipc, 'datetime')
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.clock.now.return_value = datetime(2026, 10, 16)

    def test_extracts_requested_month_national_levels_and_all_series(self):
        frame = ipc.parse_ipc(csv_data(), date(2026, 9, 1))
        self.assertEqual(list(frame.columns), ['fecha', *ipc.IPC_SERIES])
        self.assertEqual(frame.iloc[0].tolist(), [date(2026, 9, 1), 0, *range(201, 218)])

    def test_unpublished_month_is_skipped(self):
        self.assertTrue(ipc.parse_ipc(csv_data(), date(2026, 10, 1)).empty)

    def test_incomplete_month_fails(self):
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            ipc.parse_ipc(csv_data(missing=True), date(2026, 9, 1))

    def test_duplicate_series_fails(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            ipc.parse_ipc(csv_data(duplicate=True), date(2026, 9, 1))

    @patch.object(ipc.requests, 'get')
    def test_missing_file_is_skipped(self, get):
        for status, content in [(404, b''), (200, b'<input value="Error/Default" />')]:
            get.return_value = Mock(status_code=status, content=content)
            self.assertTrue(ipc.fetch_ipc(date(2026, 12, 1)).empty)
            self.assertEqual(get.call_args.args[0], ipc.CSV_URL)

    @patch.object(ipc.requests, 'get')
    def test_server_error_is_not_treated_as_unpublished(self, get):
        get.return_value = Mock(status_code=503)
        get.return_value.raise_for_status.side_effect = requests.HTTPError('503')
        with self.assertRaises(requests.HTTPError):
            ipc.fetch_ipc(date(2026, 9, 1))

    @patch.object(ipc, 'DoltDBManager')
    @patch.object(ipc, 'fetch_ipc', return_value=pd.DataFrame())
    @patch.object(ipc, 'fetch_dolthub_data')
    def test_no_new_data_never_opens_database(self, latest, fetch, manager):
        self.clock.now.return_value = datetime(2027, 2, 1)
        latest.return_value = pd.DataFrame({'DATE': [date(2026, 12, 1)]})
        ipc.main()
        fetch.assert_called_once_with(date(2027, 1, 1))
        manager.assert_not_called()

    @patch.object(ipc, 'DoltDBManager')
    @patch.object(ipc.requests, 'get')
    @patch.object(ipc, 'fetch_dolthub_data')
    def test_available_month_is_stored_and_committed(self, latest, get, manager):
        latest.return_value = pd.DataFrame({'DATE': [date(2026, 8, 1)]})
        get.return_value = Mock(status_code=200, content=csv_data())
        db = manager.return_value
        db.query.return_value = [{'affected_rows': 1}]
        ipc.main()
        self.assertEqual(get.call_args.args[0], ipc.CSV_URL)
        self.assertEqual(db.query.call_args.args[1], (date(2026, 9, 1), 0, *range(201, 218)))
        db.dolt_add.assert_called_once_with('ipc_argentina')
        db.dolt_commit.assert_called_once()
        db.disconnect.assert_called_once()

    @patch.object(ipc, 'DoltDBManager')
    @patch.object(ipc, 'fetch_ipc')
    @patch.object(ipc, 'fetch_dolthub_data')
    def test_current_or_future_month_never_fetches_indec(self, latest, fetch, manager):
        for last_month in (date(2026, 9, 1), date(2026, 10, 1)):
            with self.subTest(last_month=last_month):
                latest.return_value = pd.DataFrame({'DATE': [last_month]})
                ipc.main()
        fetch.assert_not_called()
        manager.assert_not_called()
        self.assertEqual(str(self.clock.now.call_args.args[0]), 'America/Argentina/Buenos_Aires')

    @patch.object(ipc, 'fetch_ipc')
    @patch.object(ipc, 'fetch_dolthub_data')
    def test_empty_dolthub_table_fails_before_download(self, latest, fetch):
        latest.return_value = pd.DataFrame({'DATE': [None]})
        with self.assertRaisesRegex(RuntimeError, 'empty'):
            ipc.main()
        fetch.assert_not_called()


if __name__ == '__main__':
    unittest.main()
