import { Component, type ErrorInfo, type ReactNode } from 'react'

interface State { error: Error | null }

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('UI error:', error, info)
  }

  render() {
    if (this.state.error) {
      return (
        <div className="h-full grid place-items-center p-6">
          <div className="max-w-md text-center">
            <h1 className="text-lg font-semibold text-danger mb-2">문제가 발생했습니다</h1>
            <p className="text-sm text-muted mb-4">{this.state.error.message}</p>
            <button
              className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-surface"
              onClick={() => { this.setState({ error: null }); location.reload() }}
            >
              새로고침
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

/** 칸 하나의 오류 울타리 — 한 칸이 그리다 터져도 화면 전체가 비지 않는다. 그 자리에 무엇이 터졌는지와 「다시 그리기」 를 둔다.
 *  `resetKey` 가 바뀌면(다른 리포트 · 다른 주소) 저절로 다시 그린다. */
export class PanelBoundary extends Component<{ name: string; children: ReactNode; resetKey?: unknown }, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(`UI error in ${this.props.name}:`, error, info)
  }

  componentDidUpdate(prev: { resetKey?: unknown }) {
    if (this.state.error && prev.resetKey !== this.props.resetKey) this.setState({ error: null })
  }

  render() {
    if (this.state.error) {
      return (
        <div role="alert" className="rounded-lg border border-danger/40 bg-danger/10 p-3 text-xs text-danger space-y-1">
          <div className="font-medium">「{this.props.name}」 칸을 그리다 오류가 났습니다 — 다른 칸은 그대로 쓸 수 있습니다.</div>
          <div className="mono break-words">{this.state.error.message}</div>
          <button
            className="rounded border border-danger/40 px-2 py-0.5 hover:bg-danger/10"
            onClick={() => this.setState({ error: null })}
          >
            다시 그리기
          </button>
        </div>
      )
    }
    return this.props.children
  }
}
