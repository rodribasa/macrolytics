import {
  useEffect,
  useMemo,
  useState,
} from 'react'

import { fetchDolt } from '../api/dolt.js'
import {
  calculateSeriesVariations,
  normalizeNumericRows,
} from '../utils/series.js'
import {
  formatNumber,
  formatPercentage,
  formatPeriod,
} from '../utils/formatters.js'
import { createLineTrace } from '../utils/charts.js'

import ChartCard from './ChartCard.jsx'
import PlotlyChart from './PlotlyChart.jsx'
import StatCard from './StatCard.jsx'


const BASKETS_QUERY = `
  SELECT
    periodo,
    cba_adulto_equivalente_ars,
    inversa_coeficiente_engel,
    cbt_adulto_equivalente_ars,
    cba_hogar_2_ars,
    cbt_hogar_2_ars
  FROM canastas_basicas_argentina
  ORDER BY periodo ASC
`

const basketColumns = [
  'cba_adulto_equivalente_ars',
  'cbt_adulto_equivalente_ars',
  'cba_hogar_2_ars',
  'cbt_hogar_2_ars',
]


function formatARS(value) {
  return Number.isFinite(value)
    ? `$ ${formatNumber(value, { maximumFractionDigits: 0 })}`
    : 'N/A'
}


function variationSummary(variations) {
  const monthly = variations.monthly.at(-1)?.value ?? null
  const annual = variations.annual.at(-1)?.value ?? null
  return `Mensual ${formatPercentage(monthly, 1)} · Interanual ${formatPercentage(annual, 1)}`
}


function BasicBaskets() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    let cancelled = false

    async function load() {
      try {
        const result = await fetchDolt(BASKETS_QUERY)
        if (!result.length) {
          throw new Error('No hay datos de canastas básicas')
        }
        if (!cancelled) {
          setRows(normalizeNumericRows(result, ['periodo']))
        }
      } catch (requestError) {
        if (!cancelled) {
          setError(
            requestError instanceof Error
              ? requestError.message
              : 'Error desconocido',
          )
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    load()
    return () => {
      cancelled = true
    }
  }, [])

  const variations = useMemo(() => Object.fromEntries(
    basketColumns.map((column) => [
      column,
      calculateSeriesVariations(rows, {
        valueKey: column,
        periodKey: 'periodo',
      }),
    ]),
  ), [rows])

  const latest = rows.at(-1)

  return (
    <section className="social-section">
      <div className="social-section-heading">
        <p className="social-kicker">Umbrales de ingreso</p>
        <h2>Canasta básica alimentaria y total</h2>
        <p>
          Valores mensuales de INDEC para el Gran Buenos Aires. La CBA
          determina la línea de indigencia y la CBT, la línea de pobreza.
        </p>
        {latest && (
          <p className="last-updated">
            Último período: {formatPeriod(latest.periodo)}
          </p>
        )}
      </div>

      {loading && <p className="section-status">Cargando canastas…</p>}
      {error && <div className="error">Error al cargar canastas: {error}</div>}

      {!loading && !error && latest && (
        <>
          <section className="stats social-stats">
            <StatCard
              label="CBA por adulto equivalente"
              value={formatARS(latest.cba_adulto_equivalente_ars)}
              subinfo={variationSummary(
                variations.cba_adulto_equivalente_ars,
              )}
            />
            <StatCard
              label="CBT por adulto equivalente"
              value={formatARS(latest.cbt_adulto_equivalente_ars)}
              subinfo={variationSummary(
                variations.cbt_adulto_equivalente_ars,
              )}
            />
            <StatCard
              label="Línea de indigencia · hogar de 4"
              value={formatARS(latest.cba_hogar_2_ars)}
              subinfo={variationSummary(variations.cba_hogar_2_ars)}
            />
            <StatCard
              label="Línea de pobreza · hogar de 4"
              value={formatARS(latest.cbt_hogar_2_ars)}
              subinfo={variationSummary(variations.cbt_hogar_2_ars)}
            />
          </section>

          <div className="chart-row social-chart-row">
            <ChartCard
              title="Canastas por adulto equivalente"
              subtitle="Valores mensuales en pesos corrientes."
            >
              <PlotlyChart
                height={430}
                data={[
                  createLineTrace(rows, 'CBA', {
                    xKey: 'periodo',
                    yKey: 'cba_adulto_equivalente_ars',
                    mode: 'lines',
                  }),
                  createLineTrace(rows, 'CBT', {
                    xKey: 'periodo',
                    yKey: 'cbt_adulto_equivalente_ars',
                    mode: 'lines',
                  }),
                ]}
                layout={{
                  hovermode: 'x unified',
                  xaxis: { title: 'Período' },
                  yaxis: { title: 'Pesos corrientes' },
                }}
              />
            </ChartCard>

            <ChartCard
              title="Ingreso mínimo para un hogar de cuatro integrantes"
              subtitle="Hogar 2 de los ejemplos oficiales de INDEC."
            >
              <PlotlyChart
                height={430}
                data={[
                  createLineTrace(rows, 'Línea de indigencia', {
                    xKey: 'periodo',
                    yKey: 'cba_hogar_2_ars',
                    mode: 'lines',
                  }),
                  createLineTrace(rows, 'Línea de pobreza', {
                    xKey: 'periodo',
                    yKey: 'cbt_hogar_2_ars',
                    mode: 'lines',
                  }),
                ]}
                layout={{
                  hovermode: 'x unified',
                  xaxis: { title: 'Período' },
                  yaxis: { title: 'Pesos corrientes' },
                }}
              />
            </ChartCard>
          </div>
        </>
      )}
    </section>
  )
}

export default BasicBaskets
