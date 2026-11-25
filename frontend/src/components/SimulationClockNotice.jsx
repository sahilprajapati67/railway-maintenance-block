import { formatSimulationDate, simulationDateKey } from '../lib/simulationDate.js'

export default function SimulationClockNotice({
  simulationTime,
  serviceDate,
  canReset,
  onReset,
}) {
  const clockDate = simulationDateKey(simulationTime)
  const scenarioDate = simulationDateKey(serviceDate)
  if (!clockDate || !scenarioDate || clockDate === scenarioDate) return null

  return (
    <section className="simulation-clock-notice" role="status">
      <p>
        Simulated clock ({formatSimulationDate(simulationTime)}) is outside the demo day
        {' '}({formatSimulationDate(serviceDate)}). Reset to the scenario start.
      </p>
      {canReset && (
        <button type="button" onClick={onReset}>
          Reset
        </button>
      )}
    </section>
  )
}
