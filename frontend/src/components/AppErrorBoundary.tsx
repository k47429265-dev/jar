import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = { children: ReactNode };
type State = { hasError: boolean };

export class AppErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Keep diagnostics local and avoid logging user content or component props.
    console.error("JARVIS UI rendering error", error.name, info.componentStack);
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <main className="app-shell error-shell">
          <p className="eyebrow">RECOVERY</p>
          <h1>JARVIS could not render this screen.</h1>
          <p className="welcome-copy">Reload the application to try again.</p>
          <button className="retry-button" onClick={() => window.location.reload()}>
            Reload application
          </button>
        </main>
      );
    }

    return this.props.children;
  }
}
