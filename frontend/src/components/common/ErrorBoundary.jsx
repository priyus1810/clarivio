import { Component } from 'react'

export class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, errorMessage: '' }
    this.handleRetry = this.handleRetry.bind(this)
    this.handleResetHome = this.handleResetHome.bind(this)
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage:
        error?.message || 'An unexpected rendering issue occurred while displaying this view.',
    }
  }

  componentDidCatch(error, errorInfo) {
    if (typeof console !== 'undefined' && console.error) {
      console.error('CLARIVIO UI ErrorBoundary caught error:', error, errorInfo)
    }
  }

  componentDidUpdate(prevProps) {
    if (this.state.hasError && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ hasError: false, errorMessage: '' })
    }
  }

  handleRetry() {
    this.setState({ hasError: false, errorMessage: '' })
  }

  handleResetHome() {
    this.setState({ hasError: false, errorMessage: '' })
    if (typeof this.props.onNavigateDashboard === 'function') {
      this.props.onNavigateDashboard()
    }
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children
    }

    return (
      <div
        role="alert"
        className="mx-auto my-8 max-w-xl rounded-2xl border border-line-strong bg-offwhite p-6 text-ink shadow-sm"
      >
        <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-burgundy">
          View Recovery
        </p>
        <h2 className="mt-1 font-serif text-xl font-semibold text-ink">
          Unable to display this section right now
        </h2>
        <p className="mt-2 text-sm text-ink-muted">
          {this.state.errorMessage}
        </p>
        <div className="mt-5 flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={this.handleRetry}
            className="rounded-lg bg-burgundy px-4 py-2 text-xs font-medium text-white hover:opacity-95"
          >
            Try Again
          </button>
          {typeof this.props.onNavigateDashboard === 'function' && (
            <button
              type="button"
              onClick={this.handleResetHome}
              className="rounded-lg border border-line-strong bg-cream px-4 py-2 text-xs font-medium text-ink hover:bg-white"
            >
              Return to Dashboard
            </button>
          )}
        </div>
      </div>
    )
  }
}

export default ErrorBoundary

