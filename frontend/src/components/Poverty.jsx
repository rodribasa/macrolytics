import {
  useEffect,
  useMemo,
  useState,
} from 'react'

import { fetchDolt } from '../api/dolt.js'
import { normalizeNumericRows } from '../utils/series.js'
import { formatPercentage } from '../utils/formatters.js'
import {
  createBarTrace,
  createLineTrace,
} from '../utils/charts.js'

import ChartCard from './ChartCard.jsx'
import PlotlyChart from './PlotlyChart.jsx'
import StatCard from './StatCard.jsx'


const POVERTY_QUERY = `
  SELECT *
  FROM pobreza_argentina
  ORDER BY periodo ASC
`

const REGIONAL_QUERY = `
  SELECT *
  FROM pobreza_regional_argentina
  ORDER BY periodo ASC, region ASC
`


function formatSemester(period) {
  const [year, month] = String(period).slice(0, 7).split('-').map(Number)
  if (!year || !month) return 'N/A'
  return `${month <= 6 ? 'Primer' : 'Segundo'} semestre de ${year}`
}


function Poverty() {
  const [rows, setRows] = useState([])
  const [regionalRows, setRegionalRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    let cancelled = false

    async function load() {
      try {
        const [total, regional] = await Promise.all([
          fetchDolt(POVERTY_QUERY),
          fetchDolt(REGIONAL_QUERY),
        ])
        if (!total.length || !regional.length) {
          throw new Error('No hay datos de pobreza e indigencia')
        }
        if (!cancelled) {
          setRows(normalizeNumericRows(total, ['periodo']))
          setRegionalRows(
            normalizeNumericRows(regional, ['periodo', 'region']),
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
        if (!cancelled) setLoading(false)
      }
    }

    load()
    return () => {
      cancelled = true
    }
  }, [])

  const latest = rows.at(-1)
  const latestRegional = useMemo(() => {
    if (!regionalRows.length) return []
    const period = regionalRows.at(-1).periodo
    return regionalRows.filter((row) => row.periodo === period)
  }, [regionalRows])

  const povertyHouseholds = createLineTrace(rows, 'Pobreza · hogares', {
    xKey: 'periodo', yKey: 'pobreza_hogares_pct', mode: 'lines+markers',
  })
  povertyHouseholds.line = { dash: 'dot' }
  const indigenceHouseholds = createLineTrace(rows, 'Indigencia · hogares', {
    xKey: 'periodo', yKey: 'indigencia_hogares_pct', mode: 'lines+markers',
  })
  indigenceHouseholds.line = { dash: 'dot' }

  return (
    <section className="social-section">
      <div className="social-section-heading">
        <p className="social-kicker">Condiciones de vida</p>
        <h2>Pobreza e indigencia</h2>
        <p>
          Incidencia en hogares y personas, brechas promedio y apertura
          regional para los 31 aglomerados urbanos relevados por la EPH.
        </p>
        {latest && (
          <p className="last-updated">{formatSemester(latest.periodo)}</p>
        )}
      </div>

      {loading && <p className="section-status">Cargando pobreza…</p>}
      {error && <div className="error">Error al cargar pobreza: {error}</div>}

      {!loading && !error && latest && (
        <>
          <section className="stats social-stats">
            <StatCard
              label="Personas bajo la línea de pobreza"
              value={formatPercentage(latest.pobreza_personas_pct, 1)}
            />
            <StatCard
              label="Hogares bajo la línea de pobreza"
              value={formatPercentage(latest.pobreza_hogares_pct, 1)}
            />
            <StatCard
              label="Personas bajo la línea de indigencia"
              value={formatPercentage(latest.indigencia_personas_pct, 1)}
            />
            <StatCard
              label="Hogares bajo la línea de indigencia"
              value={formatPercentage(latest.indigencia_hogares_pct, 1)}
            />
            <StatCard
              label="Brecha de pobreza"
              value={formatPercentage(latest.brecha_pobreza_pct, 1)}
              subinfo="Distancia promedio respecto de la CBT"
            />
            <StatCard
              label="Brecha de indigencia"
              value={formatPercentage(latest.brecha_indigencia_pct, 1)}
              subinfo="Distancia promedio respecto de la CBA"
            />
          </section>

          <ChartCard
            title="Evolución de la pobreza y la indigencia"
            subtitle="Porcentaje de personas y hogares. Las líneas punteadas corresponden a hogares."
          >
            <PlotlyChart
              data={[
                createLineTrace(rows, 'Pobreza · personas', {
                  xKey: 'periodo', yKey: 'pobreza_personas_pct',
                }),
                povertyHouseholds,
                createLineTrace(rows, 'Indigencia · personas', {
                  xKey: 'periodo', yKey: 'indigencia_personas_pct',
                }),
                indigenceHouseholds,
              ]}
              layout={{
                hovermode: 'x unified',
                xaxis: { title: 'Semestre' },
                yaxis: { title: '% del universo correspondiente' },
              }}
            />
          </ChartCard>

          <ChartCard
            title="Pobreza e indigencia por región"
            subtitle={`${formatSemester(latest.periodo)} · porcentaje de personas.`}
          >
            <PlotlyChart
              data={[
                createBarTrace(latestRegional, 'Pobreza', {
                  xKey: 'region', yKey: 'pobreza_personas_pct',
                }),
                createBarTrace(latestRegional, 'Indigencia', {
                  xKey: 'region', yKey: 'indigencia_personas_pct',
                }),
              ]}
              layout={{
                barmode: 'group',
                xaxis: { title: 'Región', automargin: true },
                yaxis: { title: '% de personas' },
              }}
            />
          </ChartCard>
        </>
      )}
    </section>
  )
}

export default Poverty
