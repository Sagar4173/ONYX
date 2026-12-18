/**
 * Flow pagination for ONYX report exports.
 *
 * A report is rendered as one DOM tree, then sliced into fixed A4 sheets before
 * rasterisation. Capturing a single html2canvas bitmap for a long report can
 * exceed browser canvas limits and produce an empty bitmap that turns into
 * dozens of blank PDF pages. Per-sheet rasterisation keeps every canvas within
 * limits and lets findings flow across pages at block boundaries.
 */

export const PDF_PAGE_WIDTH = 794;
export const PDF_PAGE_HEIGHT = 1122;

const KEEP_WITH_NEXT_SELECTOR = ".finding-group-head, .sub-label";

const isKeepWithNext = (element) => Boolean(element?.matches?.(KEEP_WITH_NEXT_SELECTOR));

const significantChildNodes = (element) =>
  Array.from(element.childNodes).filter(
    (node) =>
      node.nodeType === Node.ELEMENT_NODE ||
      (node.nodeType === Node.TEXT_NODE && node.textContent.trim().length > 0)
  );

const textOf = (block) => {
  if (block.tagName === "PRE") return block.textContent || "";

  const clone = block.cloneNode(true);
  clone.querySelectorAll?.("br").forEach((lineBreak) => {
    lineBreak.replaceWith("\n");
  });
  return clone.textContent || "";
};

const canSplitText = (block) =>
  block?.nodeType === Node.ELEMENT_NODE &&
  (block.tagName === "PRE" || Array.from(block.children).every((child) => child.tagName === "BR"));

const wrapWithAncestors = (node, ancestors) => {
  let root = node;
  for (let index = ancestors.length - 1; index >= 0; index -= 1) {
    const shell = ancestors[index].cloneNode(false);
    shell.appendChild(root);
    root = shell;
  }
  return root;
};

const splitTextTokens = (block, rawText, fitsText) => {
  if (!rawText.trim()) return [block];

  let mode = block.tagName === "PRE" ? "lines" : "words";
  let tokens =
    mode === "lines"
      ? rawText.split("\n")
      : rawText.split(/\s+/).filter((token) => token.length > 0);

  if (tokens.length <= 1) {
    mode = "chars";
    tokens = Array.from(rawText);
  }

  const joiner = mode === "lines" ? "\n" : mode === "words" ? " " : "";
  const textFor = (slice) => slice.join(joiner);

  const pieces = [];
  let index = 0;

  while (index < tokens.length) {
    let low = 1;
    let high = tokens.length - index;
    let best = 0;

    while (low <= high) {
      const mid = Math.floor((low + high) / 2);
      if (fitsText(textFor(tokens.slice(index, index + mid)))) {
        best = mid;
        low = mid + 1;
      } else {
        high = mid - 1;
      }
    }

    if (best === 0) best = 1;

    const piece = block.cloneNode(false);
    piece.textContent = textFor(tokens.slice(index, index + best));
    pieces.push(piece);
    index += best;
  }

  return pieces;
};

const splitTextBlock = (block, page, overflows, ancestors = []) => {
  const rawText = textOf(block);
  if (!rawText.trim()) return [block];

  const pieces = splitTextTokens(block, rawText, (text) => {
    const probe = block.cloneNode(false);
    probe.textContent = text;
    const root = wrapWithAncestors(probe, ancestors);
    page.appendChild(root);
    const overflow = overflows(page);
    page.removeChild(root);
    return !overflow;
  });

  return pieces.length > 1 ? pieces : [block];
};

const splitOverflowingChildUnderHeadings = (block, shell, copy, page, overflows, ancestors) => {
  if (!canSplitText(copy)) return null;

  const prior = significantChildNodes(shell);
  if (prior.length === 0 || !prior.every(isKeepWithNext)) return null;

  const rawText = textOf(copy);
  if (!rawText.trim()) return null;

  const textPieces = splitTextTokens(copy, rawText, (text) => {
    const probeShell = block.cloneNode(false);
    for (const node of prior) probeShell.appendChild(node.cloneNode(true));
    const probe = copy.cloneNode(false);
    probe.textContent = text;
    probeShell.appendChild(probe);
    const root = wrapWithAncestors(probeShell, ancestors);
    page.appendChild(root);
    const overflow = overflows(page);
    page.removeChild(root);
    return !overflow;
  });

  if (textPieces.length <= 1) return null;

  return textPieces.map((textPiece, index) => {
    const pieceShell = block.cloneNode(false);
    if (index === 0) prior.forEach((node) => pieceShell.appendChild(node.cloneNode(true)));
    pieceShell.appendChild(textPiece);
    return pieceShell;
  });
};

const splitByChildren = (block, page, overflows, ancestors = []) => {
  const nodes = significantChildNodes(block);
  if (nodes.length < 2) return null;

  const pieces = [];
  let shell = block.cloneNode(false);

  for (const node of nodes) {
    const copy = node.cloneNode(true);
    shell.appendChild(copy);
    const root = wrapWithAncestors(shell, ancestors);
    page.appendChild(root);
    const overflow = overflows(page);
    page.removeChild(root);

    if (overflow && shell.childNodes.length > 1) {
      shell.removeChild(copy);
      const headingPieces = splitOverflowingChildUnderHeadings(
        block,
        shell,
        copy,
        page,
        overflows,
        ancestors
      );
      if (headingPieces) {
        pieces.push(...headingPieces);
        shell = block.cloneNode(false);
      } else {
        pieces.push(shell);
        shell = block.cloneNode(false);
        shell.appendChild(copy);
      }
    }
  }

  if (shell.childNodes.length > 0) pieces.push(shell);

  return pieces.length > 1 ? pieces : null;
};

const splitOversizedBlock = (block, page, overflows, ancestors = []) => {
  if (block.tagName === "PRE") {
    return splitTextBlock(block, page, overflows, ancestors);
  }

  const elementChildren = Array.from(block.children);
  const directText = Array.from(block.childNodes)
    .filter((node) => node.nodeType === Node.TEXT_NODE)
    .map((node) => node.textContent)
    .join("")
    .trim();

  if (elementChildren.length > 0 && !directText) {
    const pieces = splitByChildren(block, page, overflows, ancestors);
    if (pieces) return pieces;
  }

  if (directText || elementChildren.length === 0) {
    return splitTextBlock(block, page, overflows, ancestors);
  }

  if (elementChildren.length === 1) {
    const childPieces = splitOversizedBlock(elementChildren[0], page, overflows, [
      ...ancestors,
      block.cloneNode(false),
    ]);
    if (childPieces.length > 1) {
      return childPieces.map((piece) => {
        const shell = block.cloneNode(false);
        shell.appendChild(piece);
        return shell;
      });
    }
  }

  return [block];
};

/**
 * Replaces a report root's sections with paginated A4 sheets.
 *
 * Fixed-height sections (cover, contents, notes) keep their markup. Flow
 * sections split their header and body blocks across `.pdf-page.pdf-section`
 * sheets, moving a block to the next sheet whenever it would overflow and
 * splitting an oversized block when it cannot fit on an empty sheet.
 *
 * @param {HTMLElement} root Live, attached `.pdf-doc` element containing the
 *   report `<style>` tag and section markup.
 * @param {object} [options]
 * @param {number} [options.pageWidth]
 * @param {number} [options.pageHeight]
 * @param {(page: HTMLElement) => boolean} [options.overflows] Layout probe,
 *   overridable for tests without a layout engine.
 * @returns {HTMLElement[]} Sheet elements in reading order.
 */
export const paginateReportDocument = (root, options = {}) => {
  const {
    pageWidth = PDF_PAGE_WIDTH,
    pageHeight = PDF_PAGE_HEIGHT,
    overflows = (page) => page.scrollHeight > page.clientHeight + 0.5,
  } = options;

  const pagesContainer = document.createElement("div");
  pagesContainer.className = "pdf-pages";
  pagesContainer.style.width = `${pageWidth}px`;
  root.appendChild(pagesContainer);

  const sections = Array.from(root.children).filter(
    (child) => child !== pagesContainer && child.tagName !== "STYLE" && child.tagName !== "SCRIPT"
  );
  const pages = [];

  for (const section of sections) {
    if (!section.classList.contains("pdf-section")) {
      section.style.width = `${pageWidth}px`;
      section.style.height = `${pageHeight}px`;
      section.style.overflow = "hidden";
      pagesContainer.appendChild(section);
      pages.push(section);
      continue;
    }

    const headerElements = [];
    const blocks = [];

    for (const child of Array.from(section.children)) {
      if (child.matches(".section-head, .rule")) headerElements.push(child);
      else blocks.push(child);
    }

    const createFlowPage = () => {
      const page = document.createElement("section");
      page.className = "pdf-page pdf-section";
      pagesContainer.appendChild(page);
      pages.push(page);
      return page;
    };

    let page = createFlowPage();
    for (const header of headerElements) page.appendChild(header);

    const queue = blocks.slice();
    let guard = 0;

    const hasFlowContent = () =>
      Array.from(page.children).some(
        (child) => !headerElements.includes(child) && !isKeepWithNext(child)
      );

    const moveTrailingKeepWithNext = () => {
      const moved = [];
      while (page.lastElementChild && isKeepWithNext(page.lastElementChild)) {
        moved.unshift(page.removeChild(page.lastElementChild));
      }
      return moved;
    };

    const splitOnCurrentPage = (block) => {
      const pieces = splitOversizedBlock(block, page, overflows);
      if (pieces.length > 1) {
        queue.unshift(...pieces);
      } else {
        // A leaf that cannot be split further (for example a single giant
        // word) is placed rather than retried indefinitely. Overflow is
        // clipped by the sheet's `overflow: hidden`.
        page.appendChild(block);
      }
    };

    while (queue.length > 0) {
      guard += 1;
      if (guard > 100000) {
        throw new Error("PDF pagination did not converge.");
      }

      const block = queue.shift();
      page.appendChild(block);

      if (!overflows(page)) continue;

      page.removeChild(block);

      if (hasFlowContent()) {
        const keep = moveTrailingKeepWithNext();
        page = createFlowPage();
        for (const element of keep) page.appendChild(element);
        page.appendChild(block);

        if (!overflows(page)) continue;

        page.removeChild(block);
      }

      // The current page only holds section headers and/or keep-with-next
      // headings. Split beneath them so a heading is never stranded on its
      // own sheet and a heading plus an oversized finding cannot loop.
      splitOnCurrentPage(block);
    }

    if (section.parentNode) section.parentNode.removeChild(section);
  }

  return pages;
};

export default paginateReportDocument;
