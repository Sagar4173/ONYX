/**
 * Error Boundary Component for ONYX Platform
 * Catches JavaScript errors anywhere in the component tree and displays a fallback UI
 */
import React from "react";
import { motion } from "framer-motion";
import { ExclamationTriangleIcon, ArrowPathIcon } from "@heroicons/react/24/outline";

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null, errorInfo: null };
  }

  static getDerivedStateFromError(_error) {
    // Update state so the next render will show the fallback UI
    return { hasError: true };
  }

  componentDidCatch(error, errorInfo) {
    // Log error details
    console.error("ErrorBoundary caught an error:", error, errorInfo);
    this.setState({
      error: error,
      errorInfo: errorInfo,
    });

    // In production, you could send this to an error reporting service
    if (import.meta.env.PROD) {
      // Example: Send to error tracking service
      // errorTrackingService.log(error, errorInfo);
    }
  }

  handleRetry = () => {
    this.setState({ hasError: false, error: null, errorInfo: null });
  };

  handleReload = () => {
    window.location.reload();
  };

  render() {
    if (this.state.hasError) {
      // Fallback UI
      return (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.2 }}
          className="flex min-h-screen items-center justify-center bg-gray-950 p-4"
        >
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.2, ease: "easeOut" }}
            className="w-full max-w-md rounded-panel border border-gray-800/80 bg-[#0e1011] p-6 text-left sm:p-8"
          >
            {/* Error Icon */}
            <div className="mb-5 inline-flex h-11 w-11 items-center justify-center rounded-onyx border border-red-900/60 bg-red-950/30">
              <ExclamationTriangleIcon className="h-5 w-5 text-red-400" />
            </div>

            {/* Title */}
            <p className="eyebrow mb-3 text-gray-500">Unexpected error</p>
            <h1 className="font-display text-3xl leading-[1.02] tracking-tight text-white">
              Something went wrong
            </h1>

            {/* Description */}
            <p className="mt-3 text-xs leading-relaxed text-gray-500">
              We're sorry, but something unexpected happened. Try again, or reload the page if it
              persists.
            </p>

            {/* Error Details (Development only) */}
            {this.state.error && (
              <details className="mt-5 max-h-40 overflow-auto rounded-onyx border border-gray-800 bg-[#0b0c0d] p-4 text-left">
                <summary className="cursor-pointer select-none font-mono text-[11px] text-red-400">
                  {this.state.error.toString()}
                </summary>
                {this.state.errorInfo && (
                  <pre className="mt-2 whitespace-pre-wrap font-mono text-[10px] leading-relaxed text-gray-600">
                    {this.state.errorInfo.componentStack}
                  </pre>
                )}
              </details>
            )}

            {/* Action Buttons */}
            <div className="mt-7 flex flex-col justify-center gap-2.5 sm:flex-row">
              <button
                type="button"
                onClick={this.handleRetry}
                className="inline-flex items-center justify-center rounded-onyx bg-brass-500 px-5 py-2.5 text-[13px] font-medium text-gray-950 transition-colors hover:bg-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-gray-950"
              >
                <ArrowPathIcon className="mr-2 h-4 w-4" aria-hidden="true" />
                Try again
              </button>
              <button
                type="button"
                onClick={this.handleReload}
                className="inline-flex items-center justify-center rounded-onyx border border-gray-700 px-5 py-2.5 text-[13px] font-medium text-gray-300 transition-colors hover:border-gray-600 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-gray-950"
              >
                Reload page
              </button>
            </div>

            {/* Support Link */}
            <p className="mt-5 border-t border-gray-800/80 pt-4 text-[11px] text-gray-600">
              If the problem persists,{" "}
              <a
                href="mailto:support@onyx-platform.com"
                className="text-brass-300 underline-offset-2 hover:text-brass-200 hover:underline"
              >
                contact support
              </a>
            </p>
          </motion.div>
        </motion.div>
      );
    }

    return this.props.children;
  }
}

export default ErrorBoundary;
