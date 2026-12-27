/**
 * Admin Route Guard Component
 * Protects admin-only routes by checking user role
 */
import { motion } from "framer-motion";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuth } from "./AuthContext";
import { ShieldExclamationIcon } from "@heroicons/react/24/outline";

/**
 * Access Denied Component
 */
const AccessDenied = () => (
  <motion.div
    initial={{ opacity: 0, scale: 0.95 }}
    animate={{ opacity: 1, scale: 1 }}
    transition={{ duration: 0.3 }}
    className="min-h-[60vh] flex items-center justify-center p-8"
  >
    <div className="max-w-md rounded-panel border border-gray-800 bg-[#0e1011] p-8 text-center">
      <div className="mb-6 inline-flex h-20 w-20 items-center justify-center rounded-onyx border border-red-500/25 bg-red-500/10">
        <ShieldExclamationIcon className="h-10 w-10 text-red-300" />
      </div>
      <h1 className="mb-3 font-display text-2xl tracking-tight text-white">Access Denied</h1>
      <p className="mb-6 text-sm text-gray-400">
        You don't have permission to access this page. This area is restricted to administrators
        only.
      </p>
      <Link
        to="/dashboard"
        className="inline-flex items-center rounded-onyx bg-brass-400 px-6 py-3 font-medium text-gray-950 transition-colors hover:bg-brass-300"
      >
        Return to Dashboard
      </Link>
    </div>
  </motion.div>
);

/**
 * Admin Route Guard
 * Wraps routes that should only be accessible to admin users
 */
export const AdminRoute = ({ children }) => {
  const { user, isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  // Show loading while auth is being checked
  if (isLoading) {
    return (
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.2 }}
        className="min-h-[60vh] flex items-center justify-center"
      >
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-brass-500 border-t-transparent" />
      </motion.div>
    );
  }

  // Redirect to login if not authenticated
  if (!isAuthenticated) {
    return <Navigate to="/" state={{ from: location }} replace />;
  }

  // Check if user is admin
  const isAdmin = user?.role === "admin" || user?.role === "ADMIN";

  if (!isAdmin) {
    return <AccessDenied />;
  }

  // User is admin, render children
  return children;
};

export default AdminRoute;
