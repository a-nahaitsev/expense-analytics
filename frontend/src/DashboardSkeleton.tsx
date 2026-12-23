// Decorative stand-in for the dashboard on the logged-out screen. It holds no data.
const BAR_WIDTHS = ['92%', '74%', '61%', '48%', '33%', '21%']
const KPI_TONES = ['sk-green', 'sk-clay', '', '']

export default function DashboardSkeleton() {
  return (
    <div className="skeleton shell" aria-hidden="true">
      <header className="topbar">
        <div>
          <span className="sk sk-title" />
          <span className="sk" style={{ width: 'min(360px, 60vw)' }} />
        </div>
        <span className="btn btn-primary">Load sample</span>
      </header>

      <div className="layout">
        <section className="kpis">
          {KPI_TONES.map((tone, index) => (
            <article className="kpi" key={index}>
              <span className="sk" style={{ width: '45%' }} />
              <span className={`sk sk-value ${tone}`} />
            </article>
          ))}
        </section>

        <section className="split">
          <article className="card">
            <span className="sk" style={{ width: 180 }} />
            <div className="sk-bars">
              {BAR_WIDTHS.map((width) => (
                <span className="sk sk-green" style={{ width }} key={width} />
              ))}
            </div>
          </article>
          <article className="card">
            <span className="sk" style={{ width: 120 }} />
            <div className="sk-bars">
              {BAR_WIDTHS.map((width) => (
                <span className="sk" key={width} />
              ))}
            </div>
          </article>
        </section>

        <section className="card sk-rows">
          {BAR_WIDTHS.map((width) => (
            <div className="sk-row" key={width}>
              <span className="sk" />
              <span className="sk" />
              <span className="sk" />
              <span className="sk sk-clay" />
            </div>
          ))}
        </section>
      </div>
    </div>
  )
}
