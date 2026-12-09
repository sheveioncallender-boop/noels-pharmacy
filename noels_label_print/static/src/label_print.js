/** @odoo-module **/

import { registry } from "@web/core/registry";
import { loadJS } from "@web/core/assets";
import { downloadFile } from "@web/core/network/download";
import { user } from "@web/core/user";
import { getReportUrl } from "@web/webclient/actions/reports/utils";

const purchaseReport = "purchase.report_purchaseorder";
const labelReport = "noels_pharmacy.report_pharmacy_medication_label";
const library = "/web/static/lib/pdfjs/build/";
let dismissPrevious;

// Use Odoo's normal report payload and permissions. Never call the dispensing
// wizard again to obtain a fallback copy or after a cancelled print.
async function reportPDF(action) {
    const body = new FormData();
    body.append("data", JSON.stringify([getReportUrl(action, "pdf"), action.report_type]));
    body.append("context", JSON.stringify({ ...user.context, ...action.context }));
    body.append("token", "dummy-because-api-expects-one");
    if (odoo.csrf_token) body.append("csrf_token", odoo.csrf_token);
    const response = await fetch("/report/download", {
        method: "POST", body, credentials: "same-origin", cache: "no-store",
        signal: AbortSignal.timeout(60000),
    });
    if (!response.ok || !response.headers.get("content-type")?.includes("application/pdf")) {
        throw new Error("No report PDF received");
    }
    const file = await response.blob();
    if (await file.slice(0, 5).text() !== "%PDF-") throw new Error("Invalid report PDF");
    return file;
}

function stock(view) {
    const inches = Math.round(view.width / 72);
    if (![3, 4].includes(inches) || Math.abs(view.width - inches * 72) > 3 ||
        Math.abs(view.height - 144) > 3) {
        throw new Error("Unsupported label size");
    }
    return inches;
}

function purchasePaper({ width, height }) {
    if (![width, height].every(n => Number.isFinite(n) && n > 0)) {
        throw new Error("Invalid purchase order size");
    }
    // wkhtmltopdf rounds metric paper dimensions to whole PDF points.
    const landscape = width > height;
    const [short, long] = landscape ? [height, width] : [width, height];
    if (Math.abs(short - 595) < 2 && Math.abs(long - 842) < 2) {
        return landscape ? { width: "297mm", height: "210mm" } : { width: "210mm", height: "297mm" };
    }
    return { width: width + "pt", height: height + "pt" };
}

async function renderReport(file, doc, purchase) {
    // Render locally with Odoo's bundled PDF.js. This also works when Chrome
    // is set to download PDFs instead of opening the built-in PDF viewer.
    await loadJS(library + "pdf.js");
    const pdfjs = window.pdfjsLib;
    pdfjs.GlobalWorkerOptions.workerSrc = library + "pdf.worker.js";
    // The canvas belongs to the print iframe. Fonts registered on the parent
    // page cannot reliably be used there. Draw the embedded glyph outlines
    // directly so Windows font substitution cannot replace the text with boxes.
    const task = pdfjs.getDocument({
        data: new Uint8Array(await file.arrayBuffer()),
        ownerDocument: doc,
        disableFontFace: true,
        useSystemFonts: false,
        stopAtErrors: true,
        isEvalSupported: false,
    });
    try {
        const pdf = await task.promise;
        let paper;
        let scale = 600 / 72;
        for (let index = 1; index <= pdf.numPages; index++) {
            const page = await pdf.getPage(index);
            const view = page.getViewport({ scale: 1 });
            const size = purchase ? purchasePaper(view) : { width: stock(view) + "in", height: "2in" };
            if (index === 1) {
                paper = size;
                // Keep the combined PO print canvases within a reasonable memory
                // budget. Large orders can still use the original PDF fallback.
                if (purchase) {
                    scale = Math.min(240 / 72, Math.sqrt(48000000 / (view.width * view.height * pdf.numPages)));
                    if (scale < 120 / 72) throw new Error("Large report: use the original PDF");
                }
                const css = doc.createElement("style");
                css.textContent = `
                    @page { size: ${paper.width} ${paper.height}; margin: 0; }
                    html, body { margin: 0; padding: 0; background: white; }
                    canvas { display: block; width: ${paper.width}; height: ${paper.height};
                             break-inside: avoid; print-color-adjust: exact; }
                    canvas + canvas { break-before: page; page-break-before: always; }
                `;
                doc.head.appendChild(css);
            } else if (size.width !== paper.width || size.height !== paper.height) {
                throw new Error("Mixed page sizes");
            }
            const canvas = doc.createElement("canvas");
            const viewport = page.getViewport({ scale });
            canvas.width = Math.ceil(viewport.width);
            canvas.height = Math.ceil(viewport.height);
            doc.body.appendChild(canvas);
            await page.render({ canvasContext: canvas.getContext("2d"), viewport, intent: "print" }).promise;
            page.cleanup();
        }
        if (!paper) throw new Error("Empty report");
    } finally {
        await task.destroy();
    }
}

async function printReport(action, options, env) {
    const purchase = action.report_name === purchaseReport;
    if (action.report_type !== "qweb-pdf" || (!purchase && action.report_name !== labelReport)) return false;
    const title = purchase ? "Purchase order" : "Medication labels";
    const subject = purchase ? "the purchase order" : "the labels";
    const { ui, notification } = env.services;
    dismissPrevious?.();
    let file;
    let frame;
    let cleanupTimer;
    const cleanup = () => {
        clearTimeout(cleanupTimer);
        frame?.remove();
        frame = null;
    };
    ui.block();
    try {
        file = await reportPDF(action);
        frame = document.createElement("iframe");
        frame.title = title;
        frame.style.cssText = "position:fixed;left:-2000px;top:0;border:0;pointer-events:none";
        frame.style.width = purchase ? "210mm" : "4in";
        frame.style.height = purchase ? "297mm" : "2in";
        document.body.appendChild(frame);
        const doc = frame.contentDocument;
        doc.title = title;
        await renderReport(file, doc, purchase);
        await new Promise((resolve) => window.requestAnimationFrame(resolve));
    } catch {
        cleanup();
        if (!file) return false; // Odoo handles authentication and report errors.
    } finally {
        ui.unblock();
    }
    let requested = false;
    if (frame) {
        try {
            const printer = frame.contentWindow;
            printer.addEventListener("afterprint", () => setTimeout(cleanup, 0), { once: true });
            cleanupTimer = setTimeout(cleanup, 120000);
            printer.print();
            requested = true;
        } catch {
            cleanup();
        }
    }
    // A browser can suppress print() without throwing. Keep a short-lived
    // manual fallback for this job, never auto-download or auto-retry printing.
    const close = notification.add(requested ?
        `If the print dialog didn’t open, you can download ${subject}.` :
        `Print preview unavailable. Download ${subject} to print.`, {
        title,
        type: requested ? "info" : "warning",
        autocloseDelay: requested ? 12000 : 30000,
        buttons: [{
            name: "Download PDF",
            onClick: () => {
                downloadFile(file, purchase ? "Purchase Order.pdf" : "Medication Labels.pdf", "application/pdf");
                close();
            },
        }],
        onClose: () => { if (dismissPrevious === close) dismissPrevious = undefined; },
    });
    dismissPrevious = close;
    return true;
}

registry.category("ir.actions.report handlers").add("noels_label_print", printReport, { sequence: 5 });
