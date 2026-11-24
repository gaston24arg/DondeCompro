import { formatARS } from "@/lib/api";
import type { Merchant, Sale } from "@/lib/types";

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
