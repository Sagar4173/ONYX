import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { generatePDF } from "./pdfGenerator";
import { brandLockup, generateViewPDF } from "./pdfReportGenerator";

const pdfReportCss = readFileSync(join(process.cwd(), "src", "styles", "pdf-report.css"), "utf8");

vi.mock("./pdfGenerator", () => ({
  generatePDF: vi.fn().mockResolvedValue(undefined),
}));

const baseReport = {
  project_name: "ONYX QA",
  scan_id: "qa-live-check-001",
  findings_by_severity: { critical: 1, high: 2, medium: 3, low: 0, info: 0 },
  findings: [
    {
      severity: "high",
      title: "Reflected input",
      description: "<img src=x onerror=alert(1)>",
      file_path: "src/app.js",
      line_number: 12,
    },
  ],
};

describe("generateViewPDF", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("builds the report and hands off to generatePDF without errors", async () => {
    const toast = { success: vi.fn(), error: vi.fn() };
    const setIsGenerating = vi.fn();

    await generateViewPDF({
      report: baseReport,
      aiAnalysis: { risk_score: 60, security_score: 72 },
      reportId: "qa-live-check-001",
      setIsGenerating,
      toast,
    });

    expect(toast.error).not.toHaveBeenCalled();
    expect(toast.success).toHaveBeenCalled();
    expect(generatePDF).toHaveBeenCalledTimes(1);

    const [content, options] = generatePDF.mock.calls[0];
    expect(content.innerHTML).toContain("#8a6423");
    expect(content.innerHTML).toContain('class="group-head finding-group-head"');
    expect(content.innerHTML).not.toContain("html2pdf__page-break");
    expect(content.innerHTML).not.toContain('class="finding-group"');
    expect(options.filename).toContain("ONYX-QA");
    expect(options.format).toBe("a4");
    expect(options.margin).toBe(0);
    expect(options.backgroundColor).toBe("#f4f1ea");
    expect(setIsGenerating).toHaveBeenCalledWith(true);
    expect(setIsGenerating).toHaveBeenLastCalledWith(false);
  });

  it("uses the low-grade tone for weak security scores", async () => {
    const toast = { success: vi.fn(), error: vi.fn() };

    await generateViewPDF({
      report: baseReport,
      aiAnalysis: { risk_score: 80, security_score: 40 },
      reportId: "qa-live-check-002",
      setIsGenerating: vi.fn(),
      toast,
    });

    expect(toast.error).not.toHaveBeenCalled();
    const [content] = generatePDF.mock.calls[0];
    expect(content.innerHTML).toContain("#9c3d34");
  });

  it("uses the Obsidian & Brass palette without legacy gradients or emoji", async () => {
    await generateViewPDF({
      report: baseReport,
      aiAnalysis: { risk_score: 60, security_score: 72 },
      reportId: "qa-live-check-003",
      setIsGenerating: vi.fn(),
      toast: { success: vi.fn(), error: vi.fn() },
    });

    const [content] = generatePDF.mock.calls[0];
    expect(content.innerHTML).not.toContain("<style");
    expect(pdfReportCss).toContain("#0b0c0d");
    expect(pdfReportCss).toContain("#d3a747");
    expect(pdfReportCss).toContain("Georgia");
    expect(content.innerHTML.match(/class="brand-lockup"/g)).toHaveLength(2);
    expect(content.innerHTML.match(/src="data:image\/svg\+xml/g)).toHaveLength(2);
    expect(content.innerHTML).not.toContain("letter-spacing:7px");
    expect(content.innerHTML).not.toContain("linear-gradient");
    expect(content.innerHTML).not.toContain("#00e5ff");
    expect(content.innerHTML).not.toContain("#7c3aed");
    expect(content.innerHTML).not.toMatch(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/u);
  });

  it("escapes untrusted report content before building HTML", async () => {
    await generateViewPDF({
      report: {
        ...baseReport,
        project_name: "<script>alert(1)</script>",
      },
      aiAnalysis: null,
      reportId: "qa-live-check-004",
      setIsGenerating: vi.fn(),
      toast: { success: vi.fn(), error: vi.fn() },
    });

    const [content] = generatePDF.mock.calls[0];
    expect(content.innerHTML).toContain("&lt;script&gt;alert(1)&lt;/script&gt;");
    expect(content.innerHTML).toContain("&lt;img src=x onerror=alert(1)&gt;");
    expect(content.innerHTML).not.toContain("<script>alert(1)</script>");
    expect(content.innerHTML).not.toContain("<img src=x onerror=alert(1)>");
  });

  it("embeds the canonical outlined lockup instead of a Georgia approximation", async () => {
    await generateViewPDF({
      report: baseReport,
      aiAnalysis: { risk_score: 60, security_score: 72 },
      reportId: "qa-live-check-005",
      setIsGenerating: vi.fn(),
      toast: { success: vi.fn(), error: vi.fn() },
    });

    const [content] = generatePDF.mock.calls[0];
    const markup = content.innerHTML;

    // The ring path from public/onyx-logo.svg survives the data-URI encoding.
    expect(markup).toContain("M32%208%20L49%2015");
    // The lockup is not rebuilt from the display font.
    expect(markup).not.toContain(">NYX<");
    expect(markup).not.toContain("letter-spacing:5px");
  });

  it("sizes the lockup to the OnyxLockup cap-height ratio", () => {
    const markup = brandLockup(34);

    // ring = 0.72em, viewBox is 56 tall with a 52-unit ring
    const height = (34 * 0.72 * 56) / 52;
    const width = (height * 163.96) / 56;

    expect(markup).toContain(`height="${height.toFixed(1)}"`);
    expect(markup).toContain(`width="${width.toFixed(1)}"`);
    expect(markup).toContain('alt="ONYX"');
    expect(markup).toContain("display:block");
  });
});
