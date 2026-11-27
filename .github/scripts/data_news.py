"""Comment on one GitHub issue when published economic observations change."""

import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'etl'))
from utils.db_manager import DoltDBManager

CHECKPOINT = re.compile(r'<!-- dolt-checkpoint: ([a-z0-9]{32}) -->')
# Explicit allowlist: fx_rate (USD, UVA and CER) is never read.
DATASETS = {
    'ipc_argentina': ('IPC', 'fecha'),
    'salarios_argentina': ('Salarios', 'periodo'),
    'canastas_basicas_argentina': ('Canastas básicas', 'periodo'),
    'pobreza_argentina': ('Pobreza e indigencia', 'periodo'),
    'pobreza_regional_argentina': ('Pobreza regional', 'periodo'),
    'emae': ('EMAE', 'periodo'),
    'pbi_argentina_precios_2004': ('PBI a precios constantes', 'periodo'),
    'pbi_argentina_precios_corrientes': ('PBI a precios corrientes', 'periodo'),
    'pbi_demanda_argentina_precios_2004': ('Demanda a precios constantes', 'periodo'),
    'pbi_demanda_argentina_precios_corrientes': ('Demanda a precios corrientes', 'periodo'),
    'trade_argentina': ('Comercio exterior', 'period'),
    'fiscal_argentina': ('Fiscal', 'period'),
    'consumer_confidence_argentina': ('Confianza del consumidor', 'period'),
    'financial_sector_argentina': ('Sector financiero', 'periodo'),
    'bcra_balance_argentina': ('Balance mensual del BCRA', 'periodo'),
}
IGNORED_COLUMNS = {'compras_divisas_millones_usd', 'created_at', 'updated_at'}


def snapshot(db, table, commit):
    rows = db.query(f'SELECT * FROM `{table}` AS OF %s', (commit,))
    period = DATASETS[table][1]
    periods = {}
    for row in rows:
        values = {key: value for key, value in row.items() if key not in IGNORED_COLUMNS}
        # A row containing only an excluded daily purchase is not an observation.
        if not any(value is not None for key, value in values.items() if key != period):
            continue
        periods.setdefault(str(values[period])[:10], set()).add(tuple(sorted(values.items())))
    return periods


def changes(before, after):
    return {
        'nuevos períodos': sorted(after.keys() - before.keys()),
        'revisiones': sorted(key for key in before.keys() & after.keys() if before[key] != after[key]),
        'períodos eliminados': sorted(before.keys() - after.keys()),
    }


def summary(db, baseline, head):
    lines = []
    if baseline == head:
        return lines
    for table, (label, _) in DATASETS.items():
        delta = changes(snapshot(db, table, baseline), snapshot(db, table, head))
        for kind, periods in delta.items():
            if periods:
                # Keep comments bounded even after a large historical backfill.
                dates = ', '.join(periods) if len(periods) <= 12 else f'{periods[0]} a {periods[-1]} ({len(periods)} períodos)'
                lines.append(f'- **{label} — {kind}:** {dates}.')
    return lines


class GitHub:
    def __init__(self):
        self.base = f"{os.getenv('GITHUB_API_URL', 'https://api.github.com')}/repos/{os.environ['GITHUB_REPOSITORY']}"
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f"Bearer {os.environ['GH_TOKEN']}",
            'Accept': 'application/vnd.github+json',
            'X-GitHub-Api-Version': '2022-11-28',
        })

    def request(self, method, path, **kwargs):
        response = self.session.request(method, self.base + path, timeout=30, **kwargs)
        response.raise_for_status()
        return response.json()

    def pages(self, path, **params):
        page = 1
        while True:
            rows = self.request('GET', path, params={**params, 'per_page': 100, 'page': page})
            yield from rows
            if len(rows) < 100:
                return
            page += 1

    def issue(self):
        number = os.environ.get('DATA_NEWS_ISSUE_NUMBER', '')
        if not number.isdecimal() or int(number) <= 0:
            raise ValueError('DATA_NEWS_ISSUE_NUMBER debe ser el número de un issue existente.')
        issue = self.request('GET', f'/issues/{int(number)}')
        if 'pull_request' in issue:
            raise RuntimeError('DATA_NEWS_ISSUE_NUMBER corresponde a un PR, no a un issue.')
        if issue['state'] != 'open':
            raise RuntimeError('El issue de novedades está cerrado; reabrilo para continuar los avisos.')
        return issue


def last_checkpoint(github, issue):
    baseline = None
    for comment in github.pages(f"/issues/{issue['number']}/comments"):
        checkpoint = CHECKPOINT.search(comment.get('body') or '')
        if comment['user']['login'] == 'github-actions[bot]' and checkpoint:
            baseline = checkpoint[1]
    return baseline


def initialize(github, head):
    issue = github.issue()
    if last_checkpoint(github, issue) is None:
        github.request('POST', f"/issues/{issue['number']}/comments", json={
            'body': 'Avisos de novedades activados. A partir de esta ejecución se informarán '
                    'los cambios publicados en DoltHub. Se excluyen dólar, UVA, CER y compras '
                    'diarias de divisas del BCRA.\n\n'
                    f'<!-- dolt-checkpoint: {head} -->',
        })


def publish(db, github):
    head = db.query("SELECT DOLT_HASHOF('HEAD') AS head")[0]['head']
    issue = github.issue()
    baseline = last_checkpoint(github, issue)
    if baseline is None:
        raise RuntimeError('Falta inicializar los avisos antes de ejecutar los ETLs.')
    lines = summary(db, baseline, head)
    if lines:
        today = datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).strftime('%d/%m/%Y')
        run_url = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
        body = '\n'.join([
            f'### Novedades del {today}', '', *lines, '',
            f'[Ver ejecución]({run_url}) · [Ver datos en DoltHub](https://www.dolthub.com/repositories/rbasa/macroeconomia/commit/{head})',
            '', f'<!-- dolt-checkpoint: {head} -->',
        ])
        github.request('POST', f"/issues/{issue['number']}/comments", json={'body': body})
    print(f"Issue de novedades: {issue['html_url']}; {'resumen publicado' if lines else 'sin novedades'}")
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as output:
        output.write(f"\n[Novedades de datos]({issue['html_url']}): {'resumen publicado' if lines else 'sin novedades'}.\n")


def main():
    db = DoltDBManager()
    try:
        db.connect()
        if sys.argv[1] == 'baseline':
            head = db.query("SELECT DOLT_HASHOF('HEAD') AS head")[0]['head']
            initialize(GitHub(), head)
        else:
            publish(db, GitHub())
    finally:
        db.disconnect()


if __name__ == '__main__':
    main()
