export const frameworks = [
  {
    id: "sox",
    name: "SOX",
    fullName: "Sarbanes-Oxley Act",
    description: "Financial reporting and internal controls",
  },
  {
    id: "hipaa",
    name: "HIPAA",
    fullName: "Health Insurance Portability and Accountability Act",
    description: "Healthcare data privacy and security",
  },
  {
    id: "iso_27001",
    name: "ISO 27001",
    fullName: "ISO/IEC 27001",
    description: "Information security management",
  },
  {
    id: "pci_dss",
    name: "PCI DSS",
    fullName: "Payment Card Industry Data Security Standard",
    description: "Payment card data protection",
  },
  {
    id: "gdpr",
    name: "GDPR",
    fullName: "General Data Protection Regulation",
    description: "EU data protection and privacy",
  },
  {
    id: "soc2",
    name: "SOC 2",
    fullName: "Service Organization Control 2",
    description: "Service provider security controls",
  },
  {
    id: "nist",
    name: "NIST",
    fullName: "NIST Cybersecurity Framework",
    description: "Risk-based cybersecurity guidance",
  },
  {
    id: "cis",
    name: "CIS",
    fullName: "CIS Controls",
    description: "Cybersecurity best practices",
  },
  {
    id: "owasp",
    name: "OWASP",
    fullName: "OWASP Top 10",
    description: "Web application security risks",
  },
];

export const getScoreColor = (score) => {
  if (score >= 90) return "text-green-300 bg-green-500/[0.07]";
  if (score >= 70) return "text-brass-200 bg-brass-500/[0.07]";
  if (score >= 50) return "text-orange-300 bg-orange-500/[0.07]";
  return "text-red-300 bg-red-500/[0.07]";
};

export const getScoreBar = (score) => {
  if (score >= 90) return "bg-green-400";
  if (score >= 70) return "bg-brass-400";
  if (score >= 50) return "bg-orange-400";
  return "bg-red-400";
};

export const formatDate = (dateString) => {
  if (!dateString) return "N/A";
  const date = new Date(dateString);
  return isNaN(date.getTime()) ? "N/A" : date.toLocaleString();
};

export const getFrameworkInfo = (frameworkId) => frameworks.find((f) => f.id === frameworkId);
