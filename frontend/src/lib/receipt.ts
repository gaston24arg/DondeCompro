import { API_URL, formatARS } from "@/lib/api";
import type { Merchant, Sale } from "@/lib/types";

export interface PrintableFiscalInvoice {
  invoice_type: string;
  punto_venta: number;
  cbte_numero: number;
  receptor_name: string;
  receptor_doc_nro?: string;
  net_amount: string;
  iva_amount: string;
  total_amount: string;
  cae: string;
  cae_vto: string;
  qr_url: string;
  environment: string;
  created_at: string;
}

export function resolveMediaUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  if (url.startsWith("http://") || url.startsWith("https://") || url.startsWith("data:")) {
    return url;
  }
  const baseOrigin = API_URL.replace(/\/api\/v1\/?$/, "");
  return `${baseOrigin}${url.startsWith("/") ? "" : "/"}${url}`;
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/** Genera el enlace de WhatsApp con el comprobante formateado de la venta. */
export function buildReceiptWhatsAppUrl(merchant: Merchant, sale: Sale, customerPhone?: string): string {
  const dateStr = new Date(sale.created_at).toLocaleString("es-AR");
  const lines = [
    `*${merchant.business_name}*`,
    `${merchant.address_text}, ${merchant.city}`,
    `--------------------------------`,
    `*Comprobante de Venta:* ${sale.sale_number}`,
    `Fecha: ${dateStr}`,
    sale.customer_name ? `Cliente: ${sale.customer_name}` : null,
    `--------------------------------`,
    ...sale.items.map(
      (it) =>
        `• ${Number(it.qty)}x ${it.item_name_snapshot} — ${formatARS(it.line_total)}`
    ),
    `--------------------------------`,
    `*TOTAL: ${formatARS(sale.total_amount)}*`,
    `Estado: ${sale.status}`,
    sale.review_token ? `Código para reseña en DondeCompro: ${sale.review_token}` : null,
    ``,
    `_Comprobante interno no válido como factura fiscal._`,
  ].filter(Boolean);

  const encoded = encodeURIComponent(lines.join("\n"));
  const digits = (customerPhone || "").replace(/\D/g, "");
  return digits ? `https://wa.me/${digits}?text=${encoded}` : `https://wa.me/?text=${encoded}`;
}

/** Abre una vista de impresión limpia (formato ticket 80mm / A4) para el comprobante. */
export function printSaleReceipt(merchant: Merchant, sale: Sale): void {
  if (typeof window === "undefined") return;
  const win = window.open("", "_blank", "width=420,height=680");
  if (!win) return;

  const dateStr = new Date(sale.created_at).toLocaleString("es-AR");
  const itemsHtml = sale.items
    .map(
      (it) => `
      <tr>
        <td style="padding:4px 0;">${Number(it.qty)}x ${escapeHtml(it.item_name_snapshot)}</td>
        <td style="padding:4px 0;text-align:right;font-weight:700;">${escapeHtml(formatARS(it.line_total))}</td>
      </tr>`
    )
    .join("");

  win.document.write(`<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <title>Comprobante ${escapeHtml(sale.sale_number)}</title>
  <style>
    body { font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; max-width: 320px; margin: 0 auto; padding: 16px; font-size: 12px; }
    h1 { font-size: 16px; margin: 0 0 4px 0; text-align: center; }
    .muted { color: #475569; font-size: 11px; text-align: center; margin: 0 0 10px 0; }
    hr { border: none; border-top: 1px dashed #94a3b8; margin: 10px 0; }
    table { width: 100%; border-collapse: collapse; }
    .total { font-size: 15px; font-weight: 800; display: flex; justify-content: space-between; margin-top: 6px; }
    .badge { text-align: center; background: #f1f5f9; padding: 6px; border-radius: 6px; font-family: monospace; margin-top: 10px; }
    .foot { font-size: 10px; color: #64748b; text-align: center; margin-top: 14px; }
  </style>
</head>
<body>
  <h1>${escapeHtml(merchant.business_name)}</h1>
  <p class="muted">${escapeHtml(merchant.address_text)} · ${escapeHtml(merchant.city)}</p>
  <hr />
  <p style="margin:2px 0;"><strong>Ticket:</strong> ${escapeHtml(sale.sale_number)}</p>
  <p style="margin:2px 0;"><strong>Fecha:</strong> ${escapeHtml(dateStr)}</p>
  <p style="margin:2px 0;"><strong>Cliente:</strong> ${escapeHtml(sale.customer_name || "Consumidor final")}</p>
  <hr />
  <table><tbody>${itemsHtml}</tbody></table>
  <hr />
  <div class="total"><span>TOTAL</span><span>${escapeHtml(formatARS(sale.total_amount))}</span></div>
  ${
    sale.review_token
      ? `<div class="badge">Código reseña DondeCompro:<br/><strong>${escapeHtml(sale.review_token)}</strong></div>`
      : ""
  }
  <p class="foot">Comprobante interno no válido como factura fiscal.<br/>Emitido con DondeCompro</p>
  <script>window.onload = function(){ window.print(); };</script>
</body>
</html>`);
  win.document.close();
}

/** Abre una vista imprimible oficial de Factura Electrónica ARCA con Logo, Razón Social, CAE y QR. */
export function printFiscalInvoice(
  merchant: Merchant,
  invoice: PrintableFiscalInvoice,
  items?: { name: string; qty: number; subtotal: number }[]
): void {
  if (typeof window === "undefined") return;
  const win = window.open("", "_blank", "width=760,height=900");
  if (!win) return;

  const issuerName = merchant.invoice_business_name || merchant.business_name;
  const logoSrc = resolveMediaUrl(merchant.logo_image_url);
  const dateStr = new Date(invoice.created_at).toLocaleDateString("es-AR");
  const cbteFormatted = `${String(invoice.punto_venta).padStart(4, "0")}-${String(
    invoice.cbte_numero
  ).padStart(8, "0")}`;
  const qrImgUrl = `https://api.qrserver.com/v1/create-qr-code/?size=150x150&data=${encodeURIComponent(
    invoice.qr_url
  )}`;

  const itemsRows =
    items && items.length > 0
      ? items
          .map(
            (it) => `<tr>
              <td style="padding:6px 4px;border-bottom:1px solid #e2e8f0;">${escapeHtml(it.name)}</td>
              <td style="padding:6px 4px;border-bottom:1px solid #e2e8f0;text-align:center;">${it.qty}</td>
              <td style="padding:6px 4px;border-bottom:1px solid #e2e8f0;text-align:right;font-weight:700;">${escapeHtml(formatARS(it.subtotal))}</td>
            </tr>`
          )
          .join("")
      : `<tr>
          <td style="padding:6px 4px;border-bottom:1px solid #e2e8f0;">Venta de productos / servicios</td>
          <td style="padding:6px 4px;border-bottom:1px solid #e2e8f0;text-align:center;">1</td>
          <td style="padding:6px 4px;border-bottom:1px solid #e2e8f0;text-align:right;font-weight:700;">${escapeHtml(formatARS(invoice.total_amount))}</td>
        </tr>`;

  win.document.write(`<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <title>Factura ${escapeHtml(invoice.invoice_type)} ${escapeHtml(cbteFormatted)}</title>
  <style>
    body { font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; max-width: 720px; margin: 0 auto; padding: 24px; font-size: 13px; }
    .header { display: flex; justify-content: space-between; align-items: flex-start; border: 2px solid #072083; border-radius: 12px; padding: 16px; }
    .letter-box { border: 2px solid #072083; width: 54px; height: 54px; display: flex; flex-direction: column; align-items: center; justify-content: center; font-weight: 900; font-size: 26px; color: #072083; border-radius: 8px; }
    .logo { max-height: 60px; max-width: 160px; object-fit: contain; margin-bottom: 8px; }
    table { width: 100%; border-collapse: collapse; margin-top: 16px; }
    th { background: #f1f5f9; text-align: left; padding: 8px 4px; font-size: 11px; text-transform: uppercase; }
    .totals { margin-top: 16px; margin-left: auto; width: 260px; font-size: 13px; }
    .totals div { display: flex; justify-content: space-between; padding: 4px 0; }
    .totals .grand { font-size: 17px; font-weight: 900; border-top: 2px solid #072083; padding-top: 8px; color: #072083; }
    .footer { display: flex; justify-content: space-between; align-items: center; margin-top: 24px; padding-top: 16px; border-top: 1px solid #cbd5e1; }
    .env-badge { display: inline-block; padding: 2px 8px; border-radius: 99px; background: #fef3c7; color: #92400e; font-size: 10px; font-weight: 700; }
  </style>
</head>
<body>
  <div class="header">
    <div>
      ${logoSrc ? `<img src="${escapeHtml(logoSrc)}" alt="Logo" class="logo" />` : ""}
      <h1 style="margin:0;font-size:18px;color:#072083;">${escapeHtml(issuerName)}</h1>
      <p style="margin:4px 0 0 0;color:#475569;">${escapeHtml(merchant.address_text)} · ${escapeHtml(merchant.city)}, ${escapeHtml(merchant.province)}</p>
      ${merchant.tax_id ? `<p style="margin:2px 0 0 0;font-weight:700;">CUIT: ${escapeHtml(merchant.tax_id)}</p>` : ""}
    </div>
    <div class="letter-box">
      <span>${escapeHtml(invoice.invoice_type)}</span>
    </div>
    <div style="text-align:right;">
      <p style="margin:0;font-weight:800;font-size:15px;">FACTURA ${escapeHtml(invoice.invoice_type)}</p>
      <p style="margin:4px 0 0 0;font-family:monospace;font-size:14px;font-weight:700;">N° ${escapeHtml(cbteFormatted)}</p>
      <p style="margin:4px 0 0 0;">Fecha: ${escapeHtml(dateStr)}</p>
      <span class="env-badge">ARCA · ${escapeHtml(invoice.environment)}</span>
    </div>
  </div>

  <div style="margin-top:14px;padding:10px 14px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;">
    <strong>Receptor:</strong> ${escapeHtml(invoice.receptor_name)}
    ${invoice.receptor_doc_nro && invoice.receptor_doc_nro !== "0" ? ` · <strong>Doc:</strong> ${escapeHtml(invoice.receptor_doc_nro)}` : ""}
  </div>

  <table>
    <thead>
      <tr>
        <th>Descripción</th>
        <th style="text-align:center;">Cant.</th>
        <th style="text-align:right;">Subtotal</th>
      </tr>
    </thead>
    <tbody>${itemsRows}</tbody>
  </table>

  <div class="totals">
    <div><span>Importe Neto:</span><span>${escapeHtml(formatARS(invoice.net_amount))}</span></div>
    <div><span>IVA:</span><span>${escapeHtml(formatARS(invoice.iva_amount))}</span></div>
    <div class="grand"><span>TOTAL:</span><span>${escapeHtml(formatARS(invoice.total_amount))}</span></div>
  </div>

  <div class="footer">
    <div>
      <img src="${escapeHtml(qrImgUrl)}" alt="QR ARCA" width="120" height="120" style="border:1px solid #e2e8f0;border-radius:8px;" />
    </div>
    <div style="text-align:right;">
      <p style="margin:0;font-weight:800;font-size:14px;">CAE N°: <span style="font-family:monospace;">${escapeHtml(invoice.cae)}</span></p>
      <p style="margin:4px 0 0 0;">Vencimiento CAE: <strong>${escapeHtml(invoice.cae_vto)}</strong></p>
      <p style="margin:8px 0 0 0;font-size:11px;color:#64748b;">Comprobante autorizado por ARCA · Emitido con DondeCompro</p>
    </div>
  </div>
  <script>window.onload = function(){ window.print(); };</script>
</body>
</html>`);
  win.document.close();
}
