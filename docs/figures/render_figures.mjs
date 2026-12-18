import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const { chromium } = require(path.resolve(__dirname, "..", "..", "demo", "node_modules", "playwright-core"));

const CHROME_CANDIDATES = [
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
];
const browserExe = CHROME_CANDIDATES.find((p) => fs.existsSync(p));
if (!browserExe) throw new Error("Chrome/Edge not found");

const FIGURES = [
  { name: "fig1_citetrace_architecture", width: 1240, height: 740 },
  { name: "fig2_citetrace_workflow", width: 1340, height: 580 },
];

const browser = await chromium.launch({
  executablePath: browserExe,
  headless: true,
  args: ["--force-color-profile=srgb"],
});

try {
  for (const fig of FIGURES) {
    const svgPath = path.join(__dirname, `${fig.name}.svg`);
    const svgContent = fs.readFileSync(svgPath, "utf8");
    const html = `<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body { width: ${fig.width}px; height: ${fig.height}px; background: #fff; overflow: hidden; }
      svg { display: block; width: ${fig.width}px; height: ${fig.height}px; }
    </style></head><body>${svgContent}</body></html>`;

    const context = await browser.newContext({
      viewport: { width: fig.width, height: fig.height },
      deviceScaleFactor: 2.5,
      locale: "zh-CN",
    });
    const page = await context.newPage();
    await page.setContent(html, { waitUntil: "load" });
    await page.waitForTimeout(200);

    const pngPath = path.join(__dirname, `${fig.name}.png`);
    await page.screenshot({ path: pngPath, type: "png" });

    // Also export crisp vector PDF for direct LaTeX \includegraphics
    const pdfPath = path.join(__dirname, `${fig.name}.pdf`);
    await page.pdf({
      path: pdfPath,
      width: `${fig.width}px`,
      height: `${fig.height}px`,
      printBackground: true,
      margin: { top: 0, right: 0, bottom: 0, left: 0 },
    });

    await context.close();
    console.log(`Rendered: ${fig.name}.png & ${fig.name}.pdf`);
  }
} finally {
  await browser.close();
}
