/**
 * ONYX Security Intelligence Platform - Main Application Entry
 * Clean, modular architecture with separated concerns
 */
import { useState } from "react";
import { BrowserRouter as Router, Navigate, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "framer-motion";
import { Toaster } from "@/lib/toast";
import { OnyxLockup } from "./components/common";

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
      <OnyxLockup size={72} />
      <div className="mt-7 h-px w-40 overflow-hidden bg-gray-800">
        <div className="h-full w-1/3 animate-pulse bg-brass-400" />
      </div>
    </div>
  </div>
);

/**
 * App Content - Handles authentication routing
 */
export function AppContent() {
  const { isAuthenticated, isLoading } = useAuth();
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const location = useLocation();

  // Show loading screen while checking auth status
  if (isLoading) {
    return <LoadingScreen />;
  }

  // Normalize trailing slashes so `/verify-email/` and `/verify-email` match
  // the same public route.
  const pathname = location.pathname.replace(/\/+$/, "") || "/";

  // Pages that always render standalone, even when an account is signed in
  // (email verification links and password reset links arrive from email in
  // whatever browser session the recipient happens to have).
  const standaloneAuthRoutes = ["/verify-email", "/reset-password"];
  if (standaloneAuthRoutes.includes(pathname)) {
    return <AuthRoutingHandler authModalOpen={authModalOpen} setAuthModalOpen={setAuthModalOpen} />;
  }

  // Auth routes - redirect to dashboard if already logged in
  const authRoutes = ["/login", "/register"];
  const isAuthRoute = authRoutes.some(
    (route) => pathname === route || pathname.startsWith(route + "/")
  );

  // Public pages that always render their own standalone shell, including
  // while signed in (for example docs and legal links opened from the app).
  const standalonePublicRoutes = [
    "/landing",
    "/legal",
    "/terms",
    "/privacy",
    "/about",
    "/documentation",
    "/docs",
    "/contact",
    "/status",
  ];
  const isStandalonePublicRoute = standalonePublicRoutes.some(
    (route) => pathname === route || pathname.startsWith(route + "/")
  );

  // If authenticated and on auth route (login/register), redirect to dashboard
  if (isAuthenticated && isAuthRoute) {
    return <Navigate to="/dashboard" replace />;
  }

  // If on a standalone public page, render it regardless of session state
  if (isStandalonePublicRoute) {
    return <AuthRoutingHandler authModalOpen={authModalOpen} setAuthModalOpen={setAuthModalOpen} />;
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
