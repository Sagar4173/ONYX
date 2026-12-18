import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("html2canvas", () => ({ default: vi.fn() }));
vi.mock("jspdf", () => ({ jsPDF: vi.fn() }));

import html2canvas from "html2canvas";
import { jsPDF } from "jspdf";
import { generatePDF } from "./pdfGenerator";

const reportMarkup = `
  <style>.pdf-doc { background: #f4f1ea; }</style>
  <section class="pdf-cover"><h1>Cover</h1></section>
  <section class="pdf-section">
    <table class="section-head"><tbody><tr><td>Findings</td></tr></tbody></table>
    <div class="rule"></div>
    <div class="finding">A</div>
  </section>
  <section class="pdf-footer">Notes</section>
`;

const makeReport = () => {
  const element = document.createElement("div");
  element.className = "pdf-doc";
  element.innerHTML = reportMarkup;
  return element;
};

describe("generatePDF", () => {
  let pdf;
  let canvases;

  beforeEach(() => {
    html2canvas.mockReset();
    jsPDF.mockReset();
    canvases = [];

    html2canvas.mockImplementation(async (element) => {
      expect(element.isConnected).toBe(true);
      const pageNumber = canvases.length + 1;
      const canvas = {
        width: 1588,
        height: 2244,
        toDataURL: vi.fn(() => `data:image/jpeg;base64,page-${pageNumber}`),
      };
      canvases.push(canvas);
      return canvas;
    });

    pdf = {
      internal: {
        pageSize: {
          getWidth: () => 8.2677,
          getHeight: () => 11.6929,
        },
      },
      addPage: vi.fn(),
      addImage: vi.fn(),
      save: vi.fn(),
    };

    jsPDF.mockImplementation(function MockPdf() {
      return pdf;
    });
  });

  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("captures each A4 sheet separately and assembles the PDF page by page", async () => {
    const onStart = vi.fn();
    const onSuccess = vi.fn();
    const onError = vi.fn();

    await generatePDF(makeReport(), {
      filename: "security-report.pdf",
      onStart,
      onSuccess,
      onError,
    });

    expect(onStart).toHaveBeenCalledTimes(1);
    expect(onSuccess).toHaveBeenCalledTimes(1);
    expect(onError).not.toHaveBeenCalled();

    expect(html2canvas).toHaveBeenCalledTimes(3);
    html2canvas.mock.calls.forEach(([page, options]) => {
      expect(page.classList.contains("pdf-doc")).toBe(false);
      expect(
        page.classList.contains("pdf-cover") ||
          page.classList.contains("pdf-page") ||
          page.classList.contains("pdf-footer")
      ).toBe(true);
      expect(options).toMatchObject({
        scale: 2,
        useCORS: true,
        letterRendering: true,
        logging: false,
        backgroundColor: "#f4f1ea",
        windowWidth: 794,
        width: 794,
        height: 1122,
      });
    });

    expect(jsPDF).toHaveBeenCalledWith({
      unit: "in",
      format: "a4",
      orientation: "portrait",
      compress: true,
    });
    expect(pdf.addPage).toHaveBeenCalledTimes(2);
    expect(pdf.addImage).toHaveBeenCalledTimes(3);
    expect(pdf.addImage.mock.calls[0]).toEqual([
      "data:image/jpeg;base64,page-1",
      "JPEG",
      0,
      0,
      8.2677,
      11.6929,
    ]);
    expect(pdf.addImage.mock.calls[2][0]).toBe("data:image/jpeg;base64,page-3");
    expect(pdf.save).toHaveBeenCalledWith("security-report.pdf");

    canvases.forEach((canvas, index) => {
      expect(canvas.toDataURL).toHaveBeenCalledWith("image/jpeg", 0.98);
      expect(canvas.width).toBe(0);
      expect(canvas.height).toBe(0);
      expect(pdf.addImage.mock.calls[index][0]).toContain(`page-${index + 1}`);
    });

    expect(document.body.children).toHaveLength(0);
  });

  it("applies custom page margins around the captured sheet", async () => {
    await generatePDF(makeReport(), {
      margin: [0.1, 0.2, 0.3, 0.4],
    });

    expect(pdf.addImage.mock.calls[0]).toEqual([
      "data:image/jpeg;base64,page-1",
      "JPEG",
      0.2,
      0.1,
      8.2677 - 0.2 - 0.4,
      11.6929 - 0.1 - 0.3,
    ]);
  });

  it("reports capture failures and removes the offscreen container", async () => {
    const error = new Error("canvas capture failed");
    html2canvas.mockRejectedValueOnce(error);
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    const onSuccess = vi.fn();
    const onError = vi.fn();

    await expect(generatePDF(makeReport(), { onSuccess, onError })).rejects.toThrow(
      "canvas capture failed"
    );

    expect(onSuccess).not.toHaveBeenCalled();
    expect(onError).toHaveBeenCalledWith(error);
    expect(pdf.save).not.toHaveBeenCalled();
    expect(document.body.children).toHaveLength(0);
    consoleError.mockRestore();
  });
});
