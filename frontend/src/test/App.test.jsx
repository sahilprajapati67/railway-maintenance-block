import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import SimulationBanner from '../components/layout/SimulationBanner.jsx'

describe('SimulationBanner Component', () => {
  it('renders the mandatory simulated data disclaimer', () => {
    render(<SimulationBanner />)
    const disclaimer = screen.getByRole('banner', { name: /simulation disclaimer/i })
    expect(disclaimer).toBeInTheDocument()
    expect(disclaimer).toHaveTextContent('DEMO SIMULATION — NOT LIVE RAILWAY DATA')
  })
})
