import { Component } from 'react'

export default class AppErrorBoundary extends Component {
  state = { hasError: false }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  componentDidCatch(error, info) {
    // Keep diagnostic details out of the UI; they remain available in devtools.
    console.error('RailSync page rendering failed', error, info.componentStack)
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="app-error-fallback" role="alert">
          <div>
            <p className="app-error-eyebrow">PAGE UNAVAILABLE</p>
            <h1>We couldn’t load this page</h1>
            <p>Your work has not been submitted. Reload the page and try again.</p>
            <button onClick={() => window.location.reload()}>Reload page</button>
          </div>
        </main>
      )
    }
    return this.props.children
  }
}
