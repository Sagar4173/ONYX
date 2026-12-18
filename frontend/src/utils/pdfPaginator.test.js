import { afterEach, describe, expect, it } from "vitest";
import { PDF_PAGE_HEIGHT, PDF_PAGE_WIDTH, paginateReportDocument } from "./pdfPaginator";

const leafHeight = (node) => {
  if (!(node instanceof Element)) return 0;
  if (node.hasAttribute("data-h")) return Number(node.dataset.h);
  return Array.from(node.children).reduce((total, child) => total + leafHeight(child), 0);
};

const makeRoot = (html) => {
  const root = document.createElement("div");
  root.className = "pdf-doc";
  root.innerHTML = html;
  document.body.appendChild(root);
  return root;
};

const textOf = (page) => page.textContent.replace(/\s+/g, " ").trim();

afterEach(() => {
  document.body.innerHTML = "";
});

describe("paginateReportDocument", () => {
  it("keeps fixed sections as single sheets and flows section blocks across pages", () => {
    const root = makeRoot(`
      <style>.pdf-page { background: #f4f1ea; }</style>
      <section class="pdf-cover"><h1>Cover</h1></section>
      <section class="pdf-page pdf-toc"><h2>Contents</h2></section>
      <section class="pdf-section">
        <table class="section-head" data-h="20"><tbody><tr><td>Header</td></tr></tbody></table>
        <div class="rule" data-h="5"></div>
        <div class="finding" data-h="40">A</div>
        <div class="finding" data-h="40">B</div>
        <div class="finding" data-h="40">C</div>
      </section>
      <section class="pdf-footer">Notes</section>
    `);

    const pages = paginateReportDocument(root, {
      overflows: (page) => leafHeight(page) > 90,
    });

    expect(pages).toHaveLength(5);
    expect(pages[0].querySelector("h1").textContent).toBe("Cover");
    expect(pages[0].style.width).toBe(`${PDF_PAGE_WIDTH}px`);
    expect(pages[0].style.height).toBe(`${PDF_PAGE_HEIGHT}px`);
    expect(pages[0].style.overflow).toBe("hidden");
    expect(pages[1].querySelector("h2").textContent).toBe("Contents");

    const firstFlowPage = pages[2];
    const secondFlowPage = pages[3];
    expect(firstFlowPage.classList.contains("pdf-page")).toBe(true);
    expect(firstFlowPage.classList.contains("pdf-section")).toBe(true);
    expect(firstFlowPage.querySelectorAll(".finding")).toHaveLength(1);
    expect(textOf(firstFlowPage)).toContain("A");
    expect(firstFlowPage.querySelector(".section-head")).not.toBeNull();
    expect(firstFlowPage.querySelector(".rule")).not.toBeNull();

    expect(secondFlowPage.querySelectorAll(".finding")).toHaveLength(2);
    expect(textOf(secondFlowPage)).toContain("B");
    expect(textOf(secondFlowPage)).toContain("C");
    expect(secondFlowPage.querySelector(".section-head")).toBeNull();

    expect(pages[4].textContent).toContain("Notes");
    expect(pages[4].style.height).toBe(`${PDF_PAGE_HEIGHT}px`);

    expect(root.querySelector("style")).not.toBeNull();
    expect(Array.from(root.children).map((child) => child.tagName)).toEqual(["STYLE", "DIV"]);
    expect(pages[0].parentElement.classList.contains("pdf-pages")).toBe(true);
    expect(pages[0].parentElement.querySelectorAll(".pdf-section")).toHaveLength(2);
  });

  it("moves a severity group heading to the next page with its first finding", () => {
    const root = makeRoot(`
      <section class="pdf-section">
        <table class="section-head" data-h="20"><tbody><tr><td>Findings</td></tr></tbody></table>
        <div class="rule" data-h="5"></div>
        <table class="group-head finding-group-head" data-h="15"><tbody><tr><td>Critical</td></tr></tbody></table>
        <div class="finding" data-h="30">F1</div>
        <table class="group-head finding-group-head" data-h="15"><tbody><tr><td>High</td></tr></tbody></table>
        <div class="finding" data-h="30">F2</div>
      </section>
    `);

    const pages = paginateReportDocument(root, {
      overflows: (page) => leafHeight(page) > 100,
    });

    expect(pages).toHaveLength(2);
    expect(textOf(pages[0])).toContain("Critical");
    expect(textOf(pages[0])).toContain("F1");
    expect(textOf(pages[0])).not.toContain("High");
    expect(pages[1].children).toHaveLength(2);
    expect(pages[1].children[0].classList.contains("finding-group-head")).toBe(true);
    expect(textOf(pages[1])).toContain("High");
    expect(textOf(pages[1])).toContain("F2");
  });

  it("splits an oversized finding beneath its group heading without looping", () => {
    const parts = Array.from(
      { length: 5 },
      (_, index) => `<div data-h="30" data-part="${index + 1}">C${index + 1}</div>`
    ).join("");

    const root = makeRoot(`
      <section class="pdf-section">
        <table class="section-head" data-h="20"><tbody><tr><td>Findings</td></tr></tbody></table>
        <div class="rule" data-h="5"></div>
        <table class="group-head finding-group-head" data-h="15"><tbody><tr><td>Critical</td></tr></tbody></table>
        <div class="finding">${parts}</div>
      </section>
    `);

    const pages = paginateReportDocument(root, {
      overflows: (page) => leafHeight(page) > 100,
    });

    expect(pages).toHaveLength(2);
    expect(textOf(pages[0])).toContain("Critical");
    expect(textOf(pages[0])).toContain("C1");
    expect(textOf(pages[0])).toContain("C2");
    expect(textOf(pages[0])).not.toContain("C3");

    const partsOnPages = pages.flatMap((page) =>
      Array.from(page.querySelectorAll("[data-part]")).map((node) => ({
        page,
        text: node.textContent,
      }))
    );
    expect(partsOnPages.map(({ text }) => text)).toEqual(["C1", "C2", "C3", "C4", "C5"]);
    expect(partsOnPages[0].page).toBe(pages[0]);
    expect(partsOnPages[2].page).toBe(pages[1]);
  });

  it("splits long code blocks by line across pages without losing lines", () => {
    const lines = Array.from({ length: 10 }, (_, index) => `line ${index + 1}`);
    const root = makeRoot(`
      <section class="pdf-section">
        <table class="section-head" data-h="1"><tbody><tr><td>Code</td></tr></tbody></table>
        <div class="rule" data-h="1"></div>
        <div class="finding">
          <pre class="code">${lines.join("\n")}</pre>
        </div>
      </section>
    `);

    const pages = paginateReportDocument(root, {
      overflows: (page) => {
        const lineCount = Array.from(page.querySelectorAll("pre")).reduce(
          (total, pre) => total + (pre.textContent ? pre.textContent.split("\n").length : 0),
          0
        );
        return lineCount > 4;
      },
    });

    const pageLines = pages.map((page) =>
      Array.from(page.querySelectorAll("pre")).flatMap((pre) => pre.textContent.split("\n"))
    );

    expect(pageLines.map((page) => page.length)).toEqual([4, 4, 2]);
    expect(pageLines.flat()).toEqual(lines);
  });

  it("keeps a code label with the first code chunk and measures nested padding", () => {
    const lines = Array.from({ length: 7 }, (_, index) => `line ${index + 1}`);
    const root = makeRoot(`
      <section class="pdf-section">
        <div class="finding">
          <div class="code-wrap">
            <div class="sub-label">Vulnerable code</div>
            <pre class="code">${lines.join("\n")}</pre>
          </div>
        </div>
      </section>
    `);

    const pages = paginateReportDocument(root, {
      overflows: (page) => {
        // The finding wrapper consumes one "unit" of height, matching the
        // padding/border overhead that ancestor-aware probes must include.
        const findingCost = page.querySelector(".finding") ? 1 : 0;
        const lineCount = Array.from(page.querySelectorAll("pre")).reduce(
          (total, pre) => total + (pre.textContent ? pre.textContent.split("\n").length : 0),
          0
        );
        return findingCost + lineCount > 4;
      },
    });

    const pageLines = pages.map((page) =>
      Array.from(page.querySelectorAll("pre")).flatMap((pre) => pre.textContent.split("\n"))
    );

    expect(pageLines).toEqual([
      ["line 1", "line 2", "line 3"],
      ["line 4", "line 5", "line 6"],
      ["line 7"],
    ]);
    expect(textOf(pages[0])).toContain("Vulnerable code");
    expect(textOf(pages[1])).not.toContain("Vulnerable code");
    expect(textOf(pages[2])).not.toContain("Vulnerable code");
  });

  it("places an unbreakable empty block once instead of retrying forever", () => {
    const root = makeRoot(`
      <section class="pdf-section">
        <table class="section-head" data-h="10"><tbody><tr><td>Figure</td></tr></tbody></table>
        <div class="figure" data-h="500"></div>
      </section>
    `);

    const pages = paginateReportDocument(root, {
      overflows: (page) => leafHeight(page) > 100,
    });

    expect(pages).toHaveLength(1);
    expect(pages[0].querySelectorAll(".figure")).toHaveLength(1);
  });
});
