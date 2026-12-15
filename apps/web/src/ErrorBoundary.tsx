import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = { children: ReactNode };
type State = { hasError: boolean };

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("Frontend rendering error", error, errorInfo);
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }
    return (
      <main style={{ maxWidth: 640, margin: "15vh auto", padding: "2rem", fontFamily: "system-ui, sans-serif" }}>
        <h1>Une erreur est survenue</h1>
        <p>Rechargez l’application pour reprendre votre session.</p>
        <button type="button" onClick={() => window.location.reload()}>
          Recharger
        </button>
      </main>
    );
  }
}
