import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import SimulationClockNotice from '../components/SimulationClockNotice.jsx'

describe('Simulation clock notice', () => {
  it('shows the outside-day dates and reset control only when permitted', async () => {
    const user = userEvent.setup()
    const onReset = vi.fn()
    const { rerender } = render(
      <SimulationClockNotice
        simulationTime="2026-12-28T12:00:00Z"
        serviceDate="2026-11-21"
        canReset
        onReset={onReset}
      />,
    )

    expect(screen.getByText(
      'Simulated clock (28 Dec 2026) is outside the demo day (21 Nov 2026). Reset to the scenario start.',
    )).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reset' }))
    expect(onReset).toHaveBeenCalledOnce()

    rerender(
      <SimulationClockNotice
        simulationTime="2026-12-28T12:00:00Z"
        serviceDate="2026-11-21"
        canReset={false}
      />,
    )
    expect(screen.queryByRole('button', { name: 'Reset' })).not.toBeInTheDocument()
  })

  it('does not render a notice when the clock is on the scenario service date', () => {
    const { container } = render(
      <SimulationClockNotice
        simulationTime="2026-11-21T18:00:00Z"
        serviceDate="2026-11-21"
      />,
    )
    expect(container).toBeEmptyDOMElement()
  })
})
