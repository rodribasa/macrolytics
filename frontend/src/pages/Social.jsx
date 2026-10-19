import BasicBaskets from '../components/BasicBaskets.jsx'
import Poverty from '../components/Poverty.jsx'


function Social() {
  return (
    <div className="social-page">
      <header>
        <h1>Indicadores sociales</h1>
        <p className="subtitle">
          Ingresos mínimos, pobreza, indigencia y condiciones de vida
        </p>
      </header>

      <main>
        <Poverty />
        <BasicBaskets />
      </main>
    </div>
  )
}

export default Social
