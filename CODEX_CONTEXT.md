# Macrolytics development context

## Objective

Macrolytics is a macroeconomic dashboard for Argentina.

Architecture:

- ETLs fetch official/public economic data.
- Data is stored in Dolt/DoltHub.
- React frontend queries DoltHub directly.
- GitHub Actions updates datasets and deploys GitHub Pages.

## Frontend

Located in:

frontend/

Stack:

- React
- Vite
- react-router-dom
- Plotly
- GitHub Pages

Production:

https://rbasa.github.io/macrolytics/#/

Vite uses `/macrolytics/` as production base and `/` locally.

GitHub Pages is deployed through:

.github/workflows/publish_pages.yml

The old static `docs/` frontend is being retired.

### Reusable frontend structure

Components:

- Navbar.jsx
- Footer.jsx
- Layout.jsx
- StatCard.jsx
- ChartCard.jsx
- PlotlyChart.jsx
- VariationChart.jsx

Utilities:

- utils/series.js: calculations / numeric-series transformations
- utils/formatters.js: display formatting
- utils/charts.js: Plotly trace builders

Pages:

- HomePage.jsx
- Inflation.jsx
- economicActivity/EconomicActivity.jsx
- economicActivity/PbiAnalysis.jsx
- economicActivity/EmaeAnalysis.jsx
- TradeBalance.jsx
- FiscalBalance.jsx
- UvaAnalysis.jsx
- Expectations.jsx

Avoid putting generic formatting, series math, or Plotly trace construction
inside individual pages when it can be reused.

## Existing datasets

### IPC Argentina

Table:

ipc_argentina

ETL:

etl/populate_ipc_arg.py

Source:

INDEC's fixed `serie_ipc_divisiones.csv` URL (Latin-1, semicolon separator,
comma decimal separator). Each run queries `MAX(fecha)` on DoltHub
(`rbasa/macroeconomia`, `main`) and loads only the following month into local Dolt.
If that month is current or future in Argentina, it skips INDEC entirely.
The CSV is filtered by `Region = Nacional` and `Periodo = YYYYMM`; official codes
map its 18 index levels to database columns. There is no dated Excel lookup.
An absent month or file is a successful no-op. Incomplete or duplicate series,
invalid CSV data and other HTTP errors fail before writing. An empty source table
requires an initial historical load. `IPC_LAST_PERIODS` is no longer used.
Running locally does not publish the resulting Dolt commit.

### Argentina wages

Table:

`salarios_argentina`

ETL:

`etl/populate_salarios_arg.py`

Source:

Official INDEC wage-index CSV, with October 2016 = 100. The ETL stores the
five published nominal indices. Real-wage series are derived in the frontend
against `ipc_argentina`, using December 2016 as a common comparison base.

### Social

Tables:

- `pobreza_argentina`
- `pobreza_regional_argentina`
- `canastas_basicas_argentina`

ETLs:

- `etl/populate_poverty_arg.py`
- `etl/populate_basic_baskets_arg.py`

Sources:

Direct official INDEC workbooks. Poverty data are semiannual and cover the
31 EPH urban agglomerations from the second semester of 2016. Basic baskets
are monthly for Greater Buenos Aires from April 2016.

- Poverty: `https://www.indec.gob.ar/ftp/cuadros/sociedad/cuadros_informe_pobreza_MM_YY.xls`
  (March and September releases; `POVERTY_WORKBOOK_URL` can override it).
- Basic baskets: `https://www.indec.gob.ar/ftp/cuadros/sociedad/serie_cba_cbt.xls`.

### EMAE

ETL:

etl/populate_emae_arg.py

Each run checks Datos Argentina's fixed series IDs and INDEC's official
`sh_emae_mensual_base2004.xls` / `sh_emae_actividad_base2004.xls` workbooks.
Both provide monthly index levels with base 2004=100. Fixed workbook headers
select the three general indices and the 16 sector indices, never growth rates.
The source reaching the latest reference month takes precedence for revisions;
INDEC wins ties. Missing values fall back to the other source and existing
database values remain intact when neither source provides a value.
HTTP/connection failures permit using the other source; malformed data fail
before writing. `EMAE_LAST_PERIODS` controls the revision window (default 5).
If both sources lag behind the latest stored period, the run skips stale
revisions. The ETL validates the existing schema and clean Dolt state, loads
the batch in one transaction, and creates a local Dolt commit.

### Quarterly GDP

Tables:

- pbi_argentina_precios_2004
- pbi_argentina_precios_corrientes
- pbi_demanda_argentina_precios_2004
- pbi_demanda_argentina_precios_corrientes

ETL:

etl/populate_pbi_arg.py

Source:

Datos Argentina / INDEC quarterly national accounts, using fixed series IDs.

The tables keep constant 2004 and current prices separate. Seasonally adjusted
volume aggregates live in the constant-price tables. Analytical growth rates
should be derived outside the ETL.

### Trade

Table:

trade_argentina

ETL:

etl/populate_trade_arg.py

### Consumer confidence

Table:

consumer_confidence_argentina

ETL:

etl/populate_consumer_confidence_arg.py

Series:

- ICC nacional
- Capital
- GBA
- Interior
- Situación personal
- Situación macroeconómica
- Bienes durables e inmuebles

Historical regional/component coverage begins later than Capital.
Missing observations should remain NULL, never be replaced with zero.

### Fiscal data

Table:

fiscal_argentina

Goal:

Replicate every line of the official monthly AIF / Sector Público Nacional
cash-basis statement, plus detailed tax revenue by tax.

Important design decision:

DO NOT dynamically resolve fiscal series using fuzzy text search.

An earlier implementation used Datos Argentina search metadata and selected
the most recent matching series. This produced wrong mappings such as:

- ingresos tributarios -> ingresos no tributarios
- ingresos de operación -> remuneraciones
- superávit empresas públicas -> déficit empresas públicas

The final ETL should therefore use deterministic sources.

Current intended design:

1. Official monthly Hacienda AIF Excel, downloaded from
   `https://www.argentina.gob.ar/economia/sechacienda/infoestadistica`:
   read every published balance-sheet row directly from the `TOTAL` column.
   The index links XLS/XLSX, ZIP and RAR files; RAR uses `bsdtar`
   (`libarchive-tools` in Actions). July 2026 uses the fixed official XLSX
   from its monthly release because that month is absent from the index.
   Monthly titles are checked when present, accumulated sheets are excluded,
   and missing months fail the revision window. ONP is no longer contacted.
   The 2026-11-30 comparison covered 57 AIF rows across 22 months: 1,252 of
   1,254 stored values matched. The authorized source change adopts Hacienda's
   July 2026 classification of 256.40 million ARS as financial investment in
   provinces/CABA rather than the previously stored remainder category.
   See `data/validation/fiscal_hacienda_comparison_2026-11-30.json`.
   Schema and clean Dolt state are checked before downloads; writes use a
   transaction, two-decimal Decimal amounts, and preserve stored values when
   incoming observations are missing.

2. Datos Argentina / IMIG:
   use fixed IDs only for detailed tax breakdown.

No accounting identity should be inferred in the ETL if the official row
exists directly in the source.

The AIF rows required include:

- Ingresos corrientes
- Ingresos impositivos
- Aportes y contribuciones seguridad social
- Ingresos no impositivos
- Ventas bienes/servicios
- Ingresos de operación
- Rentas propiedad netas
- Transferencias corrientes
- Otros ingresos
- Superávit operativo empresas públicas

- Gastos corrientes
- Gastos consumo y operación
  - Remuneraciones
  - Bienes y servicios
  - Otros gastos
- Intereses y otras rentas
  - Intereses netos
  - Otras rentas
- Prestaciones seguridad social
- Otros gastos corrientes
- Transferencias corrientes
  - Sector privado
  - Sector público
    - Provincias y CABA
    - Universidades
    - Otras
  - Sector externo
- Otros gastos
- Déficit operativo empresas públicas

- Resultado económico
- Recursos de capital
- Gastos de capital
  - Inversión real directa
  - Transferencias de capital
    - Provincias y CABA
    - Otras
  - Inversión financiera
    - Provincias y CABA
    - Resto

- Ingresos antes de figurativos
- Gastos antes de figurativos
- Resultado financiero antes de figurativos

- Contribuciones figurativas
  - Tesoro Nacional
  - Recursos afectados
  - Organismos descentralizados
  - Seguridad social
  - PAMI/fondos/otros

- Gastos figurativos
- Ingresos después de figurativos
- Gastos primarios después de figurativos
- Gastos después de figurativos
- Resultado primario
- Resultado financiero

Memo:
- Rentas percibidas BCRA
- Rentas públicas percibidas por FGS y otros
- Intereses pagados intra-sector público

Detailed tax breakdown from IMIG:

- IVA
- Ganancias
- Débitos y créditos
- Bienes personales
- Combustibles
- Derechos de exportación
- Derechos de importación
- Impuestos internos
- Resto tributarios

All fiscal values are millions of current ARS.

Pending backlog:
build constant-price equivalents for fiscal analysis.

## UVA

Page:

frontend/src/pages/UvaAnalysis.jsx

Data:

fx_rate

Pairs:

- UVA_ARS
- USD_ARS
- USDB_ARS

UVA/USD official = UVA ARS / official USD mid
UVA/USD blue = UVA ARS / blue USD mid

DoltHub query results are limited, so the frontend needs date chunking
(approximately six-month chunks) to retrieve the full history from 2017 onward.

## Expectations section

Page:

frontend/src/pages/Expectations.jsx

Current dataset:

consumer_confidence_argentina

Analysis should emphasize:

- current ICC level
- monthly change in index points
- 12-month change in index points
- temporal trajectory
- component decomposition
- regional decomposition

Do not treat a change in an index as a conventional percentage return unless
there is a methodological reason to do so.

Future additions:

- government confidence index
- business confidence
- inflation expectations

## GitHub Actions

Daily ETL workflow updates datasets and pushes Dolt commits.

React/GitHub Pages deployment is separate and only runs when:

- frontend/** changes
- publish_pages.yml changes
- manually triggered

A data refresh does not require redeploying the frontend because the frontend
queries DoltHub at runtime.

## Coding preferences

- Prefer straightforward code over unnecessary abstractions.
- Abstract genuinely reusable calculations / formatting / charts.
- Avoid duplicate utility logic inside pages.
- Fixed economic-series IDs are preferable to heuristic search.
- Missing economic values -> NULL, never zero unless zero is actually published.
- Keep workflow and ETL output concise.
