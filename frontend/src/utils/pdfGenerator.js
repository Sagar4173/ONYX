/**
 * HTML-to-PDF handoff for generated ONYX reports.
 *
 * The report template owns its own visual language, so this module deliberately
 * does not rewrite colors or inject extra headers. It only configures html2pdf
 * for A4 output, preserves the supplied background, and honours the
 * `html2pdf__page-break` marker used by the report sections.
 */
import html2pdf from "html2pdf.js";

const DEFAULT_WIDTH = 794;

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

  const container = document.createElement("div");
  container.style.cssText = `
    position: fixed;
    left: -10000px;
    top: 0;
    width: ${DEFAULT_WIDTH}px;
    background: ${backgroundColor};
  `;

  let clonedElement;

  try {
    clonedElement = element.cloneNode(true);
    container.appendChild(clonedElement);
    document.body.appendChild(container);

    const pdfOptions = {
      margin: Array.isArray(margin) ? margin : [margin, margin, margin, margin],
      filename,
      image: { type: "jpeg", quality },
      html2canvas: {
        scale,
        useCORS: true,
        letterRendering: true,
        logging: false,
        backgroundColor,
        windowWidth: DEFAULT_WIDTH,
      },
      jsPDF: {
        unit: "in",
        format,
        orientation,
        compress: true,
      },
      pagebreak: {
        mode: ["legacy"],
      },
    };

    await html2pdf().set(pdfOptions).from(clonedElement).save();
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
