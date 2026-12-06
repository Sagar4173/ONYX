/**
 * ONYX Security Intelligence Platform - Main Application Entry
 * Clean, modular architecture with separated concerns
 */
import { useState } from "react";
import { BrowserRouter as Router, Navigate, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "framer-motion";
import { Toaster } from "react-hot-toast";
import { OnyxLogo } from "./components/common";

// Core Components
import { AuthProvider, useAuth, AuthRoutingHandler } from "./components/auth";
import { MainLayout } from "./layouts";

import ErrorBoundary from "./components/common/ErrorBoundary";

// Create QueryClient with enhanced settings
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 3,
      staleTime: 5 * 60 * 1000,
      gcTime: 10 * 60 * 1000,
      refetchOnWindowFocus: false,
      refetchInterval: 30000,
    },
  },
});

/**
 * Loading Screen Component
 */
const LoadingScreen = () => (
  <div className="onyx-canvas flex min-h-screen items-center justify-center">
    <div className="flex flex-col items-center">
      <OnyxLogo className="h-14 w-14" />
      <p className="mt-5 font-display text-3xl tracking-wide text-white">ONYX</p>
      <p className="mt-2 font-mono text-[9px] uppercase tracking-[0.24em] text-gray-500">
        Security Intelligence
      </p>
      <div className="mt-7 h-px w-40 overflow-hidden bg-gray-800">
        <div className="h-full w-1/3 animate-pulse bg-brass-400" />
      </div>
    </div>
  </div>
);

/**
 * App Content - Handles authentication routing
 */
function AppContent() {
  const { isAuthenticated, isLoading } = useAuth();
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const location = useLocation();

  // Show loading screen while checking auth status
  if (isLoading) {
    return <LoadingScreen />;
  }

  // Auth routes - redirect to dashboard if already logged in
  const authRoutes = ["/login", "/register"];
  const isAuthRoute = authRoutes.some(
    (route) => location.pathname === route || location.pathname.startsWith(route)
  );

  // Public routes that don't require authentication
  const _publicRoutes = ["/verify-email", "/legal", "/terms", "/about", "/docs"];
  // If authenticated and on auth route (login/register), redirect to dashboard
  if (isAuthenticated && isAuthRoute) {
    return <Navigate to="/dashboard" replace />;
  }

  // If authenticated, show main layout with all routes
  if (isAuthenticated) {
    return <MainLayout />;
  }

  // If not authenticated, handle public routes or show auth modal
  return <AuthRoutingHandler authModalOpen={authModalOpen} setAuthModalOpen={setAuthModalOpen} />;
}

/**
 * Main App Component
 * Provides all context providers and global configuration
 */
function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <MotionConfig reducedMotion="user">
          <AuthProvider>
            <Router>
              <AppContent />
            </Router>
          </AuthProvider>

          {/* Global Toast Notifications */}
          <Toaster
            position="top-right"
            reverseOrder={false}
            gutter={8}
            containerStyle={{ zIndex: 9999 }}
            toastOptions={{
              duration: 4000,
              style: {
                background: "#111314",
                color: "#f4f1ea",
                border: "1px solid rgba(244, 241, 234, 0.1)",
                borderRadius: "10px",
                boxShadow: "0 24px 48px -24px rgba(0, 0, 0, 0.9)",
                fontSize: "13px",
                maxWidth: "480px",
              },
              success: {
                duration: 3000,
                iconTheme: { primary: "#5daf78", secondary: "#111314" },
              },
              error: {
                duration: 5000,
                iconTheme: { primary: "#d06f66", secondary: "#111314" },
              },
              loading: {
                duration: Infinity,
                iconTheme: { primary: "#d3a747", secondary: "#111314" },
              },
            }}
          />
        </MotionConfig>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}

export default App;
