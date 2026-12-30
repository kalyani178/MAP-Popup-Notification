
import json
import os
import time
import base64
from datetime import datetime
from email.message import EmailMessage
from zoneinfo import ZoneInfo
from html import escape

import gspread
from google.oauth2.service_account import Credentials
from google.oauth2.credentials import Credentials as GmailCredentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build


IST = ZoneInfo("Asia/Kolkata")


# -----------------------------------------
# WAIT UNTIL 8:00 AM IST
# -----------------------------------------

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

    print(
        f"Waiting until 8:00 AM IST: "
        f"{wait_seconds:.0f} seconds."
    )

    while True:

        remaining = (
            target - datetime.now(IST)
        ).total_seconds()

        if remaining <= 0:
            break

        time.sleep(min(remaining, 30))

    print("8:00 AM IST reached.")


wait_until_8_am()

TODAY = datetime.now(IST).date()


# -----------------------------------------
# ENVIRONMENT VARIABLES
# -----------------------------------------

SHEET_ID = os.environ["GOOGLE_SHEET_ID"]

RECIPIENTS = [
    item.strip()
    for item in os.environ["RECIPIENT_EMAILS"].split(",")
    if item.strip()
]

if not RECIPIENTS:
    raise ValueError("No recipient email addresses configured.")

SERVICE_ACCOUNT_INFO = json.loads(
    os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]
)


# -----------------------------------------
# GOOGLE SHEETS CONNECTION
# -----------------------------------------

SHEETS_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets.readonly"
]

sheet_credentials = Credentials.from_service_account_info(
    SERVICE_ACCOUNT_INFO,
    scopes=SHEETS_SCOPES
)

client = gspread.authorize(sheet_credentials)

spreadsheet = client.open_by_key(SHEET_ID)

worksheet = spreadsheet.get_worksheet(0)

print("Google Sheet connected successfully.")


# -----------------------------------------
# GMAIL API OAUTH 2.0 CONNECTION
# -----------------------------------------

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send"
]

gmail_credentials = GmailCredentials(
    token=None,
    refresh_token=os.environ["GMAIL_REFRESH_TOKEN"],
    token_uri="https://oauth2.googleapis.com/token",
    client_id=os.environ["GMAIL_CLIENT_ID"],
    client_secret=os.environ["GMAIL_CLIENT_SECRET"],
    scopes=GMAIL_SCOPES
)

gmail_credentials.refresh(Request())

gmail_service = build(
    "gmail",
    "v1",
    credentials=gmail_credentials
)

# Automatically identify authorized Gmail account
profile = gmail_service.users().getProfile(
    userId="me"
).execute()

SENDER = profile["emailAddress"]

print("Gmail API connected successfully.")
print(f"Authorized Gmail account: {SENDER}")


# -----------------------------------------
# PARSE DEADLINE DATES
# -----------------------------------------

def parse_deadline(value):

    value = str(value).strip()

    if not value:
        return None

    formats = (
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%m-%d-%Y",
        "%d %b %Y",
        "%d %B %Y"
    )

    for fmt in formats:

        try:
            return datetime.strptime(
                value,
                fmt
            ).date()

        except ValueError:
            pass

    return None


# -----------------------------------------
# READ GOOGLE SHEET RECORDS
# -----------------------------------------

rows = worksheet.get_all_values()

header_index = next(
    (
        i for i, row in enumerate(rows)
        if "Action Item" in [
            str(cell).strip().replace("\u00a0", " ")
            for cell in row
        ]
    ),
    None
)

if header_index is None:

    raise ValueError(
        "Could not find the 'Action Item' header row."
    )


headers = [
    str(cell).strip().replace("\u00a0", " ")
    for cell in rows[header_index]
]

columns = [
    (i, name)
    for i, name in enumerate(headers)
    if name
]

due_items = []

for row in rows[header_index + 1:]:

    record = {
        name: row[i].strip() if i < len(row) else ""
        for i, name in columns
    }

    if not record.get("Action Item", "").strip():
        continue

    deadline = parse_deadline(
        record.get("Deadline Date", "")
    )

    if deadline == TODAY:

        due_items.append(record)


print(
    f"Today's due action items: {len(due_items)}"
)


# -----------------------------------------
# STOP IF NO DEADLINES ARE DUE TODAY
# -----------------------------------------

if not due_items:

    print(
        f"No action items due today "
        f"({TODAY:%d-%m-%Y}). No email sent."
    )

    raise SystemExit(0)


# -----------------------------------------
# PREPARE EMAIL CONTENT
# -----------------------------------------

date_label = TODAY.strftime("%d-%m-%Y")

display_columns = [
    col for col in headers
    if col and any(col in item for item in due_items)
]

header_html = "".join(
    f"<th style='border:1px solid #ccc;"
    f"padding:8px;background:#f2f2f2;'>"
    f"{escape(col)}</th>"
    for col in display_columns
)

body_rows = []

for item in due_items:

    body_rows.append(
        "<tr>" + "".join(
            f"<td style='border:1px solid #ccc;padding:8px;'>"
            f"{escape(str(item.get(col, '') or 'Not Available'))}"
            f"</td>"
            for col in display_columns
        ) + "</tr>"
    )


html = f"""
<html>
<body style="font-family:Arial,sans-serif;">

<p>Hello Team,</p>

<p>
Please find below the MAP Action Items with a deadline of
<b>{date_label}</b>.
</p>

<p>
<b>Total due action items: {len(due_items)}</b>
</p>

<table style="border-collapse:collapse;
font-family:Arial,sans-serif;font-size:13px;">

<thead>
<tr>{header_html}</tr>
</thead>

<tbody>
{''.join(body_rows)}
</tbody>

</table>

<p>
Regards,<br>
MAP Action Item Reminder<br>
DYP Akurdi
</p>

</body>
</html>
"""


# -----------------------------------------
# SEND EMAILS THROUGH GMAIL API
# -----------------------------------------

sent_count = 0
failed_count = 0

for recipient in RECIPIENTS:

    try:

        message = EmailMessage()

        message["Subject"] = (
            f"MAP Daily Action Item Deadline Reminder - "
            f"DYP Akurdi - {date_label}"
        )

        message["From"] = SENDER
        message["To"] = recipient

        message.set_content(
            f"Hello Team,\n\n"
            f"There are {len(due_items)} MAP Action Items "
            f"due today ({date_label}).\n\n"
            f"Please view this email in HTML format for details.\n\n"
            f"Regards,\n"
            f"MAP Action Item Reminder\n"
            f"DYP Akurdi"
        )

        message.add_alternative(
            html,
            subtype="html"
        )

        raw_message = base64.urlsafe_b64encode(
            message.as_bytes()
        ).decode()

        gmail_service.users().messages().send(
            userId="me",
            body={"raw": raw_message}
        ).execute()

        sent_count += 1

        print(
            f"Email successfully sent to {recipient}."
        )

    except Exception as e:

        failed_count += 1

        print(
            f"Failed to send email to {recipient}: {e}"
        )


# -----------------------------------------
# FINAL REPORT
# -----------------------------------------

print("--------------------------------")
print("MAP Daily Deadline Reminder")
print(f"Date: {date_label}")
print(f"Total due items: {len(due_items)}")
print(f"Emails sent: {sent_count}")
print(f"Emails failed: {failed_count}")
print("--------------------------------")


if failed_count > 0:

    raise RuntimeError(
        f"{failed_count} email(s) failed to send."
    )
