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
  formatPercentage,
  formatPeriod,
} from '../utils/formatters.js'
import { createLineTrace } from '../utils/charts.js'

import ChartCard from './ChartCard.jsx'
import PlotlyChart from './PlotlyChart.jsx'
import StatCard from './StatCard.jsx'


const WAGES_QUERY = `
  SELECT
    periodo,
    indice_privado_registrado,
    indice_publico,
    indice_total_registrado,
    indice_privado_no_registrado,
    indice_total
  FROM salarios_argentina
  ORDER BY periodo ASC
`

const wageColumns = [
  {
    key: 'indice_total',
    label: 'Total',
  },
  {
    key: 'indice_total_registrado',
    label: 'Total registrado',
  },
  {
    key: 'indice_privado_registrado',
    label: 'Privado registrado',
  },
  {
    key: 'indice_publico',
    label: 'Público',
  },
  {
    key: 'indice_privado_no_registrado',
    label: 'Privado no registrado',
  },
]

const REAL_WAGE_BASE_PERIOD = '2016-12-01'


function latestValue(series) {
  return series.at(-1)?.value ?? null
}


function Wages({ ipcRows }) {
  const [wageRows, setWageRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    let cancelled = false

    async function loadWages() {
      try {
        setLoading(true)
        setError(null)

        const result = await fetchDolt(WAGES_QUERY)
        if (!result.length) {
          throw new Error('No hay datos de salarios')
        }

        if (!cancelled) {
          setWageRows(
            normalizeNumericRows(result, ['periodo']),
          )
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

    loadWages()

    return () => {
      cancelled = true
    }
  }, [])

  const analysis = useMemo(() => {
    if (!ipcRows.length || !wageRows.length) {
      return null
    }

    const ipcByPeriod = new Map(
      ipcRows.map((row) => [row.fecha, row]),
    )
    const commonRows = wageRows
      .map((wageRow) => ({
        ...wageRow,
        ...ipcByPeriod.get(wageRow.periodo),
      }))
      .filter((row) => (
        Number.isFinite(row.indice_total)
        && Number.isFinite(row.nivel_general)
        && Number.isFinite(
          row.vivienda_agua_electricidad_gas_combustibles,
        )
      ))

    const baseRow = commonRows.find(
      (row) => row.periodo === REAL_WAGE_BASE_PERIOD,
    )
    if (!baseRow) {
      return null
    }

    const realRows = commonRows.map((row) => {
      const realRow = {
        periodo: row.periodo,
      }

      wageColumns.forEach(({ key }) => {
        const wageValue = row[key]
        const baseWageValue = baseRow[key]

        realRow[key] = (
          Number.isFinite(wageValue)
          && Number.isFinite(baseWageValue)
          && row.nivel_general !== 0
          && baseRow.nivel_general !== 0
        )
          ? 100
            * (wageValue / baseWageValue)
            / (row.nivel_general / baseRow.nivel_general)
          : null
      })

      realRow.indice_disponible_vivienda = (
        row.vivienda_agua_electricidad_gas_combustibles !== 0
        && baseRow.vivienda_agua_electricidad_gas_combustibles !== 0
      )
        ? 100
          * (row.indice_total / baseRow.indice_total)
          / (
            row.vivienda_agua_electricidad_gas_combustibles
            / baseRow.vivienda_agua_electricidad_gas_combustibles
          )
        : null

      return realRow
    })

    const nominalVariations = calculateSeriesVariations(
      commonRows,
      {
        valueKey: 'indice_total',
        periodKey: 'periodo',
      },
    )
    const realVariations = calculateSeriesVariations(
      realRows,
      {
        valueKey: 'indice_total',
        periodKey: 'periodo',
      },
    )
    const availableVariations = calculateSeriesVariations(
      realRows,
      {
        valueKey: 'indice_disponible_vivienda',
        periodKey: 'periodo',
      },
    )

    return {
      period: realRows.at(-1).periodo,
      realRows,
      nominalVariations,
      realVariations,
      availableVariations,
    }
  }, [ipcRows, wageRows])

  return (
    <section className="price-section">
      <div className="price-section-heading">
        <p className="price-kicker">Poder adquisitivo</p>
        <h2>Salario real</h2>
        <p>
          Índices salariales de INDEC deflactados por el IPC nacional,
          con base diciembre de 2016 = 100.
        </p>

        {analysis && (
          <p className="last-updated">
            Último período comparable:{' '}
            {formatPeriod(analysis.period)}
          </p>
        )}
      </div>

      {loading && (
        <p className="section-status">
          Cargando datos de salarios...
        </p>
      )}

      {error && (
        <div className="error">
          Error al cargar salarios: {error}
        </div>
      )}

      {!loading && !error && !analysis && (
        <div className="error">
          No hay un período base común entre salarios e IPC.
        </div>
      )}

      {!loading && !error && analysis && (
        <>
          <section className="stats wage-stats">
            <StatCard
              label="Salario real mensual"
              value={formatPercentage(
                latestValue(analysis.realVariations.monthly),
              )}
              subinfo="Respecto del mes anterior"
            />

            <StatCard
              label="Salario real interanual"
              value={formatPercentage(
                latestValue(analysis.realVariations.annual),
              )}
              subinfo="Respecto del mismo mes del año anterior"
            />

            <StatCard
              label="Salario disponible mensual"
              value={formatPercentage(
                latestValue(analysis.availableVariations.monthly),
              )}
              subinfo="Respecto del mes anterior"
            />

            <StatCard
              label="Salario disponible interanual"
              value={formatPercentage(
                latestValue(analysis.availableVariations.annual),
              )}
              subinfo="Frente a vivienda y servicios"
            />

            <StatCard
              label="Salario nominal mensual"
              value={formatPercentage(
                latestValue(analysis.nominalVariations.monthly),
              )}
              subinfo="Respecto del mes anterior"
            />

            <StatCard
              label="Salario nominal interanual"
              value={formatPercentage(
                latestValue(analysis.nominalVariations.annual),
              )}
              subinfo="Respecto del mismo mes del año anterior"
            />
          </section>

          <ChartCard
            title="Salario real y salario disponible"
            subtitle="Salario real: índice salarial / IPC general. Salario disponible (aproximación): índice salarial total / IPC de vivienda, agua, electricidad, gas y otros combustibles. No representa ingreso disponible después de gastos efectivos."
          >
            <PlotlyChart
              data={[
                ...wageColumns.map(({ key, label }) => (
                  createLineTrace(
                    analysis.realRows,
                    `Real ${label}`,
                    {
                      xKey: 'periodo',
                      yKey: key,
                      mode: 'lines',
                    },
                  )
                )),
                createLineTrace(
                  analysis.realRows,
                  'Disponible frente a vivienda y servicios',
                  {
                    xKey: 'periodo',
                    yKey: 'indice_disponible_vivienda',
                    mode: 'lines',
                  },
                ),
              ]}
              layout={{
                hovermode: 'x unified',
                xaxis: {
                  title: 'Período',
                },
                yaxis: {
                  title: 'Índice real (diciembre 2016 = 100)',
                },
              }}
            />
          </ChartCard>
        </>
      )}
    </section>
  )
}

export default Wages
