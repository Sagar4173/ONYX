/**
 * HTML-to-PDF export for generated ONYX reports.
 *
 * The report DOM is paginated into A4 sheets first, then each sheet is
 * rasterised with html2canvas and appended to a jsPDF document. Capturing
 * one page at a time keeps canvases below browser size limits; a single
 * bitmap of a long findings report otherwise comes back empty and produces
 * blank PDF pages. The report template owns its visual language, so this
 * module only handles pagination, capture, and assembly.
 */
import html2canvas from "html2canvas";
import { jsPDF } from "jspdf";
import { PDF_PAGE_HEIGHT, PDF_PAGE_WIDTH, paginateReportDocument } from "./pdfPaginator";

export const generatePDF = async (element, options = {}) => {
  const {
    filename = `report-${new Date().toISOString().split("T")[0]}.pdf`,
    format = "a4",
    orientation = "portrait",
    margin = 0,
    quality = 0.98,
    scale = 2,
    backgroundColor = "#f4f1ea",
    onStart = () => {},
    onSuccess = () => {},
    onError = () => {},
  } = options;

  onStart();

  const marginValues = Array.isArray(margin) ? margin : [margin, margin, margin, margin];
  const [marginTop = 0, marginLeft = 0, marginBottom = 0, marginRight = 0] = marginValues;

  const container = document.createElement("div");
  container.style.cssText = `
    position: fixed;
    left: -10000px;
    top: 0;
    width: ${PDF_PAGE_WIDTH}px;
    background: ${backgroundColor};
  `;

  try {
    const reportRoot = element.cloneNode(true);
    container.appendChild(reportRoot);
    document.body.appendChild(container);

    const pages = paginateReportDocument(reportRoot, {
      pageWidth: PDF_PAGE_WIDTH,
      pageHeight: PDF_PAGE_HEIGHT,
    });

    if (pages.length === 0) {
      throw new Error("The report did not produce any pages.");
    }

    // Keep only the current sheet in the live document while html2canvas
    // clones the DOM, so a long report is not re-cloned in full for every
    // page capture.
    const pagesContainer = pages[0].parentNode;
    if (pagesContainer && pagesContainer.parentNode === reportRoot) {
      reportRoot.removeChild(pagesContainer);
    }

    const pdf = new jsPDF({
      unit: "in",
      format,
      orientation,
      compress: true,
    });

    const pdfPageWidth = pdf.internal.pageSize.getWidth();
    const pdfPageHeight = pdf.internal.pageSize.getHeight();
    const contentWidth = Math.max(0, pdfPageWidth - marginLeft - marginRight);
    const contentHeight = Math.max(0, pdfPageHeight - marginTop - marginBottom);

    for (let index = 0; index < pages.length; index += 1) {
      const page = pages[index];
      reportRoot.appendChild(page);

      try {
        const canvas = await html2canvas(page, {
          scale,
          useCORS: true,
          letterRendering: true,
          logging: false,
          backgroundColor,
          windowWidth: PDF_PAGE_WIDTH,
          width: PDF_PAGE_WIDTH,
          height: PDF_PAGE_HEIGHT,
        });

        if (index > 0) pdf.addPage();
        const image = canvas.toDataURL("image/jpeg", quality);
        pdf.addImage(image, "JPEG", marginLeft, marginTop, contentWidth, contentHeight);
        canvas.width = 0;
        canvas.height = 0;
      } finally {
        if (page.parentNode === reportRoot) reportRoot.removeChild(page);
      }
    }

    pdf.save(filename);
    onSuccess();
  } catch (error) {
    console.error("PDF generation error:", error);
    onError(error);
    throw error;
  } finally {
    if (container.parentNode) {
      container.parentNode.removeChild(container);
    }
  }
};

export default { generatePDF };
