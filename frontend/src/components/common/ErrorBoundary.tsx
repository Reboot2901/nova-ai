import { Component, type ErrorInfo, type ReactNode } from 'react';
import { AlertTriangle, RotateCcw } from 'lucide-react';

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  errorMessage: string;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, errorMessage: '' };

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      errorMessage: error.message || 'An unexpected interface error occurred.',
    };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('NOVA UI ErrorBoundary caught error:', error, info.componentStack);
  }

  handleReset = (): void => {
    this.setState({ hasError: false, errorMessage: '' });
  };

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-[#070B14] text-[#E6F1FF] flex items-center justify-center p-6">
          <div className="nova-glass rounded-2xl max-w-lg w-full p-6 space-y-4">
            <div className="flex items-center gap-3 text-[#EF4444]">
              <AlertTriangle className="w-6 h-6 shrink-0" />
              <h1 className="text-lg font-semibold">NOVA Interface Recovery</h1>
            </div>
            <p className="text-sm text-[#94A3B8] leading-relaxed">
              An unexpected rendering error occurred. Your saved local conversations and preferences
              remain intact.
            </p>
            <div className="rounded-lg bg-[#070B14]/80 border border-[#EF4444]/30 p-3 text-xs font-mono text-[#FCA5A5] break-words">
              {this.state.errorMessage}
            </div>
            <div className="flex flex-wrap gap-3 pt-1">
              <button
                type="button"
                onClick={this.handleReset}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#00D9FF]/15 text-[#67E8F9] border border-[#00D9FF]/40 hover:bg-[#00D9FF]/25 text-sm font-medium cursor-pointer"
              >
                <RotateCcw className="w-4 h-4" />
                Retry View
              </button>
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#111C2E] text-[#E6F1FF] border border-slate-700 hover:border-slate-500 text-sm font-medium cursor-pointer"
              >
                Reload NOVA
              </button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
