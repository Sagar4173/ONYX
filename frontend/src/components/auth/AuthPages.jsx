/**
 * Auth Pages
 * Authentication-related page components
 */
import React from "react";
import { motion } from "framer-motion";
import { useLocation, useNavigate, Navigate } from "react-router-dom";
import { ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import { PageTransition } from "../ui/StyleComponents";
import { useAuth, AuthModal, EmailVerification } from "./index";

/**
 * Marketing pages are code-split, but the lazy wrappers must be created once at
 * module scope. Creating them during render (as this file used to do) means
 * every navigation produced a brand-new lazy component that suspended again on
 * every retry, so React Router's transition never committed and the previous
 * page stayed on screen until a manual refresh.
 */
const loadLandingPage = () => import("../marketing/LandingPage");
const LandingPage = React.lazy(loadLandingPage);
const DataPolicy = React.lazy(() => import("../marketing/DataPolicy"));
const TermsOfService = React.lazy(() => import("../marketing/TermsOfService"));
const AboutPage = React.lazy(() => import("../marketing/AboutPage"));
const DocumentationPage = React.lazy(() => import("../marketing/DocumentationPage"));
const PrivacyPolicy = React.lazy(() => import("../marketing/PrivacyPolicy"));
const ContactPage = React.lazy(() => import("../marketing/ContactPage"));
const StatusPage = React.lazy(() => import("../marketing/StatusPage"));

// The landing route is served from the shared shell, but its chunk is lazy.
// Start that fetch as soon as the shell evaluates so the hero does not wait
// for a second request after auth state resolves.
if (typeof window !== "undefined" && window.location.pathname === "/") {
  loadLandingPage().catch(() => {});
}

/**
 * Email Verification Page Component
 */
export const EmailVerificationPage = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();

  const searchParams = new URLSearchParams(location.search);
  const token = searchParams.get("token");

  const handleVerificationContinue = () => {
    if (isAuthenticated) {
      navigate("/dashboard", {
        state: {
          message: "Email verified successfully!",
          from: "verification",
        },
        replace: true,
      });
    } else {
      navigate("/login?verified=1", { replace: true });
    }
  };

  const handleVerificationError = () => {
    navigate(isAuthenticated ? "/dashboard" : "/login", { replace: true });
  };

  return (
    <EmailVerification
      token={token}
      onSuccess={handleVerificationContinue}
      onError={handleVerificationError}
    />
  );
};

/**
 * Password Reset Page Component
 */
export const PasswordResetPage = () => {
  const location = useLocation();
  const navigate = useNavigate();

  const searchParams = new URLSearchParams(location.search);
  const token = searchParams.get("token");

  const _handleResetSuccess = () => {
    // The account is not signed in from a reset link; send them to sign in
    // with the new password instead of a protected route that would bounce.
    navigate("/login", {
      state: {
        message: "Password reset successfully! Please log in with your new password.",
      },
    });
  };

  const handleSwitchToLogin = () => {
    navigate("/login");
  };

  if (!token) {
    return (
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        className="mx-auto w-full max-w-md rounded-panel border border-red-900/50 bg-[#0e1011] p-6 text-left sm:p-8"
      >
        <div className="mb-5 flex h-11 w-11 items-center justify-center rounded-onyx border border-red-900/60 bg-red-950/30">
          <ExclamationTriangleIcon className="h-5 w-5 text-red-400" />
        </div>
        <p className="eyebrow mb-3 text-red-400/80">Account recovery</p>
        <h2 className="font-display text-3xl leading-[1.02] tracking-tight text-white">
          Invalid reset link
        </h2>
        <p className="mt-3 text-xs leading-relaxed text-gray-500">
          This password reset link is invalid or has expired. Request a new one from the sign-in
          screen.
        </p>
        <button
          onClick={handleSwitchToLogin}
          className="mt-7 w-full rounded-onyx border border-gray-700 px-4 py-2.5 text-[13px] font-medium text-gray-200 transition-colors hover:border-brass-500/40 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
        >
          Back to sign in
        </button>
      </motion.div>
    );
  }

  return (
    <AuthModal
      isOpen={true}
      onClose={handleSwitchToLogin}
      initialView="reset-password"
      resetToken={token}
    />
  );
};

/**
 * Auth Routing Handler
 * Handles routing for unauthenticated users
 */
export const AuthRoutingHandler = ({
  authModalOpen: _authModalOpen,
  setAuthModalOpen: _setAuthModalOpen,
}) => {
  const location = useLocation();
  const navigate = useNavigate();

  const publicRoutes = [
    "/landing",
    "/login",
    "/register",
    "/reset-password",
    "/verify-email",
    "/legal",
    "/terms",
    "/about",
    "/docs",
    "/documentation",
    "/privacy",
    "/contact",
    "/status",
  ];

  const pathname = location.pathname.replace(/\/+$/, "") || "/";
  const verifiedNotice =
    new URLSearchParams(location.search).get("verified") === "1"
      ? "Email verified. Sign in to open your workspace."
      : null;

  const isPublicRoute =
    pathname === "/" ||
    publicRoutes.some((route) => pathname === route || pathname.startsWith(route + "/"));

  if (isPublicRoute) {
    return (
      <div className="min-h-screen bg-gray-950">
        <PageTransition>
          <React.Suspense
            fallback={
              <div className="flex min-h-screen items-center justify-center">
                <div className="h-8 w-8 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
              </div>
            }
          >
            {pathname === "/" || pathname === "/landing" ? (
              <LandingPage />
            ) : pathname === "/login" ? (
              <div className="min-h-screen flex items-center justify-center p-4">
                <AuthModal
                  isOpen={true}
                  onClose={() => navigate("/")}
                  initialView="login"
                  notice={verifiedNotice}
                />
              </div>
            ) : pathname === "/register" ? (
              <div className="min-h-screen flex items-center justify-center p-4">
                <AuthModal isOpen={true} onClose={() => navigate("/")} initialView="register" />
              </div>
            ) : pathname === "/verify-email" ? (
              <div className="min-h-screen flex items-center justify-center p-4">
                <EmailVerificationPage />
              </div>
            ) : pathname === "/reset-password" ? (
              <div className="min-h-screen flex items-center justify-center p-4">
                <PasswordResetPage />
              </div>
            ) : pathname === "/legal" ? (
              <DataPolicy />
            ) : pathname === "/terms" ? (
              <TermsOfService />
            ) : pathname === "/about" ? (
              <AboutPage />
            ) : pathname === "/documentation" || pathname === "/docs" ? (
              <DocumentationPage />
            ) : pathname === "/privacy" ? (
              <PrivacyPolicy />
            ) : pathname === "/contact" ? (
              <ContactPage />
            ) : pathname === "/status" ? (
              <StatusPage />
            ) : null}
          </React.Suspense>
        </PageTransition>
      </div>
    );
  }

  // For non-public routes when not authenticated, redirect to landing page
  return <Navigate to="/" replace />;
};

export default {
  EmailVerificationPage,
  PasswordResetPage,
  AuthRoutingHandler,
};
