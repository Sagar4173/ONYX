/**
 * Contact Page - public support intake
 *
 * Posts to /api/contact. The backend delivers the message to the support
 * inbox with the visitor's address as Reply-To, and never stores the content.
 */
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ArrowLeftIcon,
  CheckCircleIcon,
  EnvelopeIcon,
  PaperAirplaneIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import { OnyxLockup } from "../common";
import { api, getApiErrorMessage } from "../../services/api";

const TOPICS = [
  { value: "general", label: "General question" },
  { value: "security", label: "Security report" },
  { value: "bug", label: "Bug report" },
  { value: "billing", label: "Billing" },
  { value: "other", label: "Something else" },
];

const FIELD_CLASSES =
  "w-full rounded-onyx border bg-[#0b0c0d] px-3.5 py-2.5 text-[13px] text-gray-100 placeholder:text-gray-600 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40";

const EMPTY_FORM = {
  name: "",
  email: "",
  topic: "general",
  message: "",
  company: "",
};

const validate = (values) => {
  const errors = {};
  const name = values.name.trim();
  const email = values.email.trim();
  const message = values.message.trim();

  if (name.length < 2) errors.name = "Please enter your name.";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) {
    errors.email = "Enter a valid email address.";
  }
  if (message.length < 20) {
    errors.message = "Please describe your request in at least 20 characters.";
  }

  return errors;
};

const ContactPage = () => {
  const navigate = useNavigate();
  const [values, setValues] = useState(EMPTY_FORM);
  const [errors, setErrors] = useState({});
  const [status, setStatus] = useState("idle");
  const [serverError, setServerError] = useState("");

  const update = (field) => (event) => {
    const { value } = event.target;
    setValues((current) => ({ ...current, [field]: value }));
    if (errors[field]) {
      setErrors((current) => ({ ...current, [field]: undefined }));
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (status === "sending") return;

    const nextErrors = validate(values);
    setErrors(nextErrors);
    setServerError("");
    if (Object.keys(nextErrors).length > 0) return;

    setStatus("sending");
    try {
      await api.post("/contact", {
        name: values.name.trim(),
        email: values.email.trim(),
        topic: values.topic,
        message: values.message.trim(),
        company: values.company,
      });
      setStatus("sent");
      setValues(EMPTY_FORM);
    } catch (error) {
      setStatus("idle");
      setServerError(
        getApiErrorMessage(
          error,
          "We could not send your message. Please try again in a few minutes."
        )
      );
    }
  };

  const fieldClasses = (field) =>
    `${FIELD_CLASSES} ${
      errors[field]
        ? "border-red-900/70 focus:border-red-800"
        : "border-gray-800 focus:border-brass-500/50"
    }`;

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      <header className="fixed inset-x-0 top-0 z-50 border-b border-gray-800/70 bg-gray-950/95">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <Link to="/" className="group flex items-center gap-4 text-white">
            <OnyxLockup size={40} tagline={false} />
            <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              Contact
            </span>
          </Link>
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="flex items-center gap-2 text-gray-400 transition-colors hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
          >
            <ArrowLeftIcon className="h-4 w-4" />
            <span>Back</span>
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 pb-20 pt-28">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35 }}
          className="grid gap-10 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)]"
        >
          <div>
            <div className="mb-4 inline-flex items-center gap-2 rounded-onyx border border-brass-500/20 bg-brass-500/10 px-3 py-1.5">
              <EnvelopeIcon className="h-4 w-4 text-brass-300" />
              <span className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                Contact
              </span>
            </div>
            <h1 className="font-display text-3xl leading-[1.05] tracking-tight md:text-4xl">
              Talk to the team
            </h1>
            <p className="mt-4 max-w-md text-sm leading-relaxed text-gray-400">
              Questions about a scan, a finding in your report, or running ONYX on your own
              infrastructure. Send a message and we will answer within one business day.
            </p>

            <ul className="mt-8 space-y-4 border-t border-gray-800/70 pt-8">
              <li className="flex gap-3">
                <ShieldCheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-brass-400" />
                <p className="text-[13px] leading-relaxed text-gray-500">
                  <span className="text-gray-300">Security reports</span> are read first. If you
                  believe you found a vulnerability in ONYX itself, choose{" "}
                  <span className="text-gray-300">Security report</span>.
                </p>
              </li>
              <li className="flex gap-3">
                <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-brass-400" />
                <p className="text-[13px] leading-relaxed text-gray-500">
                  No account needed. Your email address is only used to reply to this message.
                </p>
              </li>
            </ul>

            <p className="mt-8 text-[12px] text-gray-600">
              Prefer email?{" "}
              <a
                href="mailto:support@ajuna.website"
                className="text-brass-300 underline-offset-2 hover:text-brass-200 hover:underline"
              >
                support@ajuna.website
              </a>
            </p>
          </div>

          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, delay: 0.05 }}
            className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6 sm:p-8"
          >
            {status === "sent" ? (
              <div className="flex h-full flex-col items-start justify-center py-6">
                <div className="mb-5 flex h-11 w-11 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/10">
                  <CheckCircleIcon className="h-5 w-5 text-brass-300" />
                </div>
                <h2 className="font-display text-2xl leading-tight tracking-tight">
                  Message received
                </h2>
                <p className="mt-3 max-w-sm text-[13px] leading-relaxed text-gray-400">
                  Thanks — your message is on its way. We reply within one business day, to the
                  address you provided.
                </p>
                <div className="mt-7 flex flex-wrap gap-3">
                  <button
                    type="button"
                    onClick={() => setStatus("idle")}
                    className="rounded-onyx border border-gray-700 px-5 py-2.5 text-[13px] font-medium text-gray-300 transition-colors hover:border-gray-600 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                  >
                    Send another message
                  </button>
                  <Link
                    to="/"
                    className="rounded-onyx bg-brass-400 px-5 py-2.5 text-[13px] font-medium text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                  >
                    Back to home
                  </Link>
                </div>
              </div>
            ) : (
              <form onSubmit={handleSubmit} noValidate className="space-y-5">
                <div className="grid gap-5 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="contact-name"
                      className="mb-1.5 block text-[10px] font-medium uppercase tracking-[0.08em] text-gray-400"
                    >
                      Name
                    </label>
                    <input
                      id="contact-name"
                      name="name"
                      type="text"
                      autoComplete="name"
                      required
                      value={values.name}
                      onChange={update("name")}
                      aria-invalid={Boolean(errors.name)}
                      aria-describedby={errors.name ? "contact-name-error" : undefined}
                      className={fieldClasses("name")}
                      placeholder="Your name"
                    />
                    {errors.name && (
                      <p id="contact-name-error" className="mt-1.5 text-[11px] text-red-400">
                        {errors.name}
                      </p>
                    )}
                  </div>

                  <div>
                    <label
                      htmlFor="contact-email"
                      className="mb-1.5 block text-[10px] font-medium uppercase tracking-[0.08em] text-gray-400"
                    >
                      Email
                    </label>
                    <input
                      id="contact-email"
                      name="email"
                      type="email"
                      autoComplete="email"
                      required
                      value={values.email}
                      onChange={update("email")}
                      aria-invalid={Boolean(errors.email)}
                      aria-describedby={errors.email ? "contact-email-error" : undefined}
                      className={fieldClasses("email")}
                      placeholder="you@company.com"
                    />
                    {errors.email && (
                      <p id="contact-email-error" className="mt-1.5 text-[11px] text-red-400">
                        {errors.email}
                      </p>
                    )}
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="contact-topic"
                    className="mb-1.5 block text-[10px] font-medium uppercase tracking-[0.08em] text-gray-400"
                  >
                    Topic
                  </label>
                  <select
                    id="contact-topic"
                    name="topic"
                    value={values.topic}
                    onChange={update("topic")}
                    className={`${fieldClasses("topic")} appearance-none`}
                  >
                    {TOPICS.map((topic) => (
                      <option key={topic.value} value={topic.value} className="bg-[#0b0c0d]">
                        {topic.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <div className="mb-1.5 flex items-baseline justify-between">
                    <label
                      htmlFor="contact-message"
                      className="block text-[10px] font-medium uppercase tracking-[0.08em] text-gray-400"
                    >
                      Message
                    </label>
                    <span className="font-mono text-[10px] text-gray-600">
                      {values.message.length}/5000
                    </span>
                  </div>
                  <textarea
                    id="contact-message"
                    name="message"
                    rows={7}
                    required
                    maxLength={5000}
                    value={values.message}
                    onChange={update("message")}
                    aria-invalid={Boolean(errors.message)}
                    aria-describedby={errors.message ? "contact-message-error" : undefined}
                    className={`${fieldClasses("message")} resize-y leading-relaxed`}
                    placeholder="Tell us what you are trying to do, or what went wrong. Include scan or report IDs if you have them."
                  />
                  {errors.message && (
                    <p id="contact-message-error" className="mt-1.5 text-[11px] text-red-400">
                      {errors.message}
                    </p>
                  )}
                </div>

                {/* Honeypot: hidden from people, filled by automated submitters. */}
                <div className="hidden" aria-hidden="true">
                  <label htmlFor="contact-company">Company</label>
                  <input
                    id="contact-company"
                    name="company"
                    type="text"
                    tabIndex={-1}
                    autoComplete="off"
                    value={values.company}
                    onChange={update("company")}
                  />
                </div>

                {serverError && (
                  <div
                    role="alert"
                    className="rounded-onyx border border-red-900/60 bg-red-950/20 px-4 py-3 text-[12px] text-red-300"
                  >
                    {serverError}
                  </div>
                )}

                <div className="flex flex-col gap-3 border-t border-gray-800/70 pt-5 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-[11px] leading-relaxed text-gray-600">
                    We use your address only to reply.
                  </p>
                  <button
                    type="submit"
                    disabled={status === "sending"}
                    className="inline-flex items-center justify-center gap-2 rounded-onyx bg-brass-400 px-6 py-2.5 text-[13px] font-medium text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {status === "sending" ? (
                      <>
                        <span className="h-3.5 w-3.5 animate-spin rounded-full border border-gray-900/40 border-t-gray-900" />
                        Sending
                      </>
                    ) : (
                      <>
                        Send message
                        <PaperAirplaneIcon className="h-4 w-4" />
                      </>
                    )}
                  </button>
                </div>
              </form>
            )}
          </motion.div>
        </motion.div>
      </main>
    </div>
  );
};

export default ContactPage;
