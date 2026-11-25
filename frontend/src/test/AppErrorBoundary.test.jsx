import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import AppErrorBoundary from '../components/ui/AppErrorBoundary.jsx'

function CrashingPage() {
  throw new Error('private render detail')
}

describe('AppErrorBoundary', () => {
  afterEach(() => vi.restoreAllMocks())

  it('shows a friendly reload action if a route render throws', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    render(<AppErrorBoundary><CrashingPage /></AppErrorBoundary>)
    expect(screen.getByRole('alert')).toHaveTextContent('We couldn’t load this page')
    expect(screen.getByRole('alert')).not.toHaveTextContent('private render detail')
    expect(screen.getByRole('button', { name: 'Reload page' })).toBeInTheDocument()
  })
})
