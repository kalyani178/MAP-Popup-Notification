
import json
import os
import smtplib
import time
from datetime import datetime
from email.message import EmailMessage
from zoneinfo import ZoneInfo
from html import escape

import gspread
from google.oauth2.service_account import Credentials

IST = ZoneInfo("Asia/Kolkata")

# Wait until exactly 8:00 AM IST before sending
def wait_until_8_am():
    now = datetime.now(IST)

    target = now.replace(
        hour=8,
        minute=0,
        second=0,
        microsecond=0
    )

    if now >= target:
        print("8:00 AM has already passed. Sending immediately.")
        return

    wait_seconds = (target - now).total_seconds()
    print(f"Waiting until 8:00 AM IST. Remaining: {wait_seconds:.0f} seconds.")

    while True:
        remaining = (target - datetime.now(IST)).total_seconds()

        if remaining <= 0:
            break

        time.sleep(min(remaining, 30))

    print("8:00 AM IST reached. Starting email delivery.")


# Wait before processing and sending reminders
wait_until_8_am()

TODAY = datetime.now(IST).date()

SHEET_ID = os.environ["GOOGLE_SHEET_ID"]
SENDER = os.environ["EMAIL_ADDRESS"]
PASSWORD = os.environ["EMAIL_PASSWORD"]

RECIPIENTS = [
    item.strip()
    for item in os.environ["RECIPIENT_EMAILS"].split(",")
    if item.strip()
]

SERVICE_ACCOUNT_INFO = json.loads(
    os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]
)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets.readonly"
]

credentials = Credentials.from_service_account_info(
    SERVICE_ACCOUNT_INFO,
    scopes=SCOPES
)

client = gspread.authorize(credentials)
spreadsheet = client.open_by_key(SHEET_ID)
worksheet = spreadsheet.get_worksheet(0)


def parse_deadline(value):
    value = str(value).strip()

    if not value:
        return None

    for fmt in (
        "%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d",
        "%d-%m-%Y", "%m-%d-%Y",
        "%d %b %Y", "%d %B %Y"
    ):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass

    return None


rows = worksheet.get_all_values()

header_index = next(
    (
        i for i, row in enumerate(rows)
        if "Action Item" in [
            str(cell).strip().replace("\u00a0", " ")
            for cell in row
        ]
    ),
    None,
)

if header_index is None:
    raise ValueError(
        "Could not find the 'Action Item' header row in the Google Sheet."
    )

headers = [
    str(cell).strip().replace("\u00a0", " ")
    for cell in rows[header_index]
]

columns = [(i, name) for i, name in enumerate(headers) if name]

due_items = []

for row in rows[header_index + 1:]:
    record = {
        name: (row[i].strip() if i < len(row) else "")
        for i, name in columns
    }

    if not record.get("Action Item", "").strip():
        continue

    if parse_deadline(record.get("Deadline Date", "")) == TODAY:
        due_items.append(record)


if not due_items:
    print(
        f"No action items are due today ({TODAY:%d-%m-%Y}). No email sent."
    )
    raise SystemExit(0)


date_label = TODAY.strftime("%d-%m-%Y")

display_columns = [
    col for col in headers
    if col and any(col in item for item in due_items)
]

header_html = "".join(
    f"<th style='border:1px solid #ccc;padding:8px;background:#f2f2f2;'>"
    f"{escape(col)}</th>"
    for col in display_columns
)

body_rows = []

for item in due_items:
    body_rows.append(
        "<tr>" + "".join(
            f"<td style='border:1px solid #ccc;padding:8px;'>"
            f"{escape(str(item.get(col, '') or 'Not Available'))}</td>"
            for col in display_columns
        ) + "</tr>"
    )

html = f"""
<html><body>
<p>Hello Team,</p>
<p>Please find below the MAP Action Items with a deadline of
<b>{date_label}</b>.</p>
<p><b>Total due action items: {len(due_items)}</b></p>
<table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:13px;">
<thead><tr>{header_html}</tr></thead>
<tbody>{''.join(body_rows)}</tbody>
</table>
<p>Regards,<br>MAP Action Item Reminder</p>
</body></html>
"""

sent_count = 0

with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
    server.login(SENDER, PASSWORD)

    for recipient in RECIPIENTS:
        message = EmailMessage()

        message["Subject"] = (
            f"MAP Daily Action Item Deadline Reminder - "
            f"DYP Akurdi - {date_label}"
        )

        message["From"] = SENDER
        message["To"] = recipient

        message.set_content(
            f"Hello Team,\n\nThere are {len(due_items)} MAP Action Items "
            f"due today ({date_label}). "
            "Please view this email in HTML format for the details.\n\n"
            "Regards,\nMAP Action Item Reminder"
        )

        message.add_alternative(html, subtype="html")

        server.send_message(message)

        sent_count += 1
        print(f"Reminder email sent to {recipient}.")

print(
    f"Reminder completed. Emails sent: {sent_count}. "
    f"Due items: {len(due_items)}."
)
