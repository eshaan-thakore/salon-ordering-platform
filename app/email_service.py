"""
email_service.py
Handles email for both order types:
  - Product orders (CSV attachment)
  - Supply orders (XLSX attachment)
Runs safely in background threads — never uses current_app.
"""

import csv
import io
import logging
from datetime import datetime

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

logger = logging.getLogger(__name__)


# ── Product order CSV ──────────────────────────────────────────────────────────

def build_csv(order: dict, items: list) -> str:
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["Salon Number:", order["salon_number"]])
    writer.writerow(["Salon Address:", order["salon_address"]])
    writer.writerow([])
    writer.writerow([
        "Unit Type", "Category", "Product Name", "Product ID",
        "Quantity", "Unit Cost", "Line Total",
    ])

    total = 0.0
    for item in items:
        line_total = item["unit_cost_snapshot"] * item["quantity"]
        total += line_total
        writer.writerow([
            item["unit_type_snapshot"],
            item["category_snapshot"],
            item["product_name_snapshot"],
            item["product_id"],
            item["quantity"],
            f"{item['unit_cost_snapshot']:.2f}",
            f"{line_total:.2f}",
        ])

    writer.writerow([])
    writer.writerow(["", "", "", "", "", "Total:", f"${total:.2f}"])
    return output.getvalue()


# ── Supply order XLSX ──────────────────────────────────────────────────────────

def build_xlsx(order: dict, items: list) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Supply Order"

    date_str = datetime.strptime(
        order["submitted_at"], "%Y-%m-%dT%H:%M:%SZ"
    ).strftime("%B %d, %Y")

    info_rows = [
        ("Submitted", date_str),
        ("Store",     order["store_name"]),
        ("Store ID",  f"#{order['store_id']}"),
        ("Address",   order["store_address"]),
    ]
    for label, value in info_rows:
        ws.append([label, value])
    for row_num in range(1, len(info_rows) + 1):
        ws.cell(row=row_num, column=1).font = Font(bold=True)

    ws.append([])

    # Note: supply items have no unit cost in your data model, so this stays
    # qty/vendor/notes only. If you add pricing to supply items later, add a
    # Line Total column here the same way as build_csv above.
    ws.append(["Item", "Quantity", "Vendor", "Notes"])
    header_row = ws.max_row
    fill = PatternFill("solid", fgColor="212529")
    for col in range(1, 5):
        cell = ws.cell(row=header_row, column=col)
        cell.font      = Font(bold=True, color="FFFFFF")
        cell.fill      = fill
        cell.alignment = Alignment(horizontal="left")

    for item in items:
        ws.append([
            item.get("name", ""),
            item.get("quantity", ""),
            "" if item.get("custom") else item.get("vendor", ""),
            item.get("notes", ""),
        ])

    for col in ws.columns:
        max_len = max(
            (len(str(cell.value)) for cell in col if cell.value), default=0
        )
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 60)

    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()


# ── Email bodies ───────────────────────────────────────────────────────────────

def _product_email_body(order: dict) -> str:
    status_note = (
        "\n⚠️  This order EXCEEDS the salon's monthly budget and requires your approval.\n"
        if order["status"] == "Pending GM Approval"
        else "\n✅  This order is within budget.\n"
    )
    return f"""New product order submitted — please review the attached CSV.
{status_note}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Salon          : {order['salon_name']} (#{order['salon_number']})
  Address        : {order['salon_address']}
  Submitted By   : {order['order_creator_name']} <{order['order_creator_email']}>
  Order Date     : {order['submitted_at']}
  Order #        : {order['id']}
  Status         : {order['status']}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Monthly Budget : ${order['budget_amount']:,.2f}
  Already Used   : ${order['used_before']:,.2f}
  This Order     : ${order['subtotal']:,.2f}
  Remaining      : ${order['budget_after_order']:,.2f}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{"  Notes: " + order['notes'] if order.get('notes') else ""}

The full order details, including line totals, are in the attached CSV file.
"""


def _supply_email_body(order: dict) -> str:
    return (
        f"A new supply order has been submitted — see attached Excel file.\n\n"
        f"{'─' * 42}\n"
        f"  Store     : {order['store_name']} (#{order['store_id']})\n"
        f"  Address   : {order['store_address']}\n"
        f"  Submitted : {datetime.strptime(order['submitted_at'], '%Y-%m-%dT%H:%M:%SZ').strftime('%B %d, %Y')}\n"
        f"  Items     : {order['item_count']}\n"
        f"  Order Ref : {order['order_ref']}\n"
        f"{'─' * 42}\n"
    )


# ── Main send function ─────────────────────────────────────────────────────────

def send_order_email(order: dict, items: list, config: dict, order_type: str = "product") -> bool:
    """
    Send order email via Resend.
    order_type: "product" → CSV attachment
                "supply"  → XLSX attachment
    Accepts config dict — safe to call from a background thread.
    """
    api_key    = config.get("RESEND_API_KEY", "")
    gm_email   = config.get("GM_EMAIL", "")
    from_email = config.get("MAIL_FROM", "orders@resend.dev")

    if not api_key or not gm_email:
        logger.warning("Resend not configured — skipping email.")
        return False

    try:
        import resend
        resend.api_key = api_key

        if order_type == "supply":
            attachment_bytes = build_xlsx(order, items)
            date_str = datetime.strptime(
                order["submitted_at"], "%Y-%m-%dT%H:%M:%SZ"
            ).strftime("%Y-%m-%d")
            filename = f"supply-order-{order['store_name'].replace(' ', '_')}-{date_str}.xlsx"
            subject  = (
                f"Supply Order — {order['store_name']} (#{order['store_id']}) "
                f"— {order['store_address']} — {date_str}"
            )
            body = _supply_email_body(order)
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            attachment_bytes = build_csv(order, items).encode("utf-8")
            salon     = order["salon_name"]
            salon_num = order["salon_number"]
            address   = order["salon_address"]
            order_id  = order["id"]
            status    = order["status"]
            date_str  = datetime.now().strftime("%Y-%m-%d")
            filename  = f"order_{order_id}_{salon.replace(' ', '_')}_{date_str}.csv"
            label = (
                "[ACTION REQUIRED] Over-Budget Order"
                if status == "Pending GM Approval"
                else "Product Order"
            )
            subject = f"{label} — {salon} (#{salon_num}) — {address} — {date_str}"
            body = _product_email_body(order)
            mime = "text/csv"

        resend.Emails.send({
            "from":    from_email,
            "to":      [gm_email],
            "subject": subject,
            "text":    body,
            "attachments": [{
                "filename": filename,
                "content":  list(attachment_bytes),
            }],
        })

        logger.info("Order email sent to %s via Resend (%s)", gm_email, order_type)
        return True

    except Exception as e:
        logger.error("Failed to send order email: %s", e)
        return False