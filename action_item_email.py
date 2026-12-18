
import streamlit as st
import gspread
import pandas as pd
import smtplib
from email.message import EmailMessage
from datetime import datetime
from zoneinfo import ZoneInfo
from google.oauth2.service_account import Credentials
from streamlit_autorefresh import st_autorefresh


# ---------------- PAGE SETTINGS ----------------

st.set_page_config(
    page_title="MAP Daily Deadline Reminder",
    page_icon="📋",
    layout="wide"
)

st.title("📋 MAP Daily Deadline Reminder")

# Refresh every 30 seconds
st_autorefresh(interval=30000, key="auto_refresh")

# Current date in India
today = datetime.now(ZoneInfo("Asia/Kolkata")).date()

st.subheader(
    f"Today's Action Items - {today.strftime('%d-%m-%Y')}"
)


# ---------------- GOOGLE SHEET CONNECTION ----------------

@st.cache_resource
def connect_google_sheet():

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets"
    ]

    credentials = Credentials.from_service_account_info(
        dict(st.secrets["gcp_service_account"]),
        scopes=scopes
    )

    return gspread.authorize(credentials)


# ---------------- LOAD ACTION ITEMS ----------------

@st.cache_data(ttl=25)
def load_action_items():

    client = connect_google_sheet()

    sheet_id = st.secrets["GOOGLE_SHEET_ID"]

    spreadsheet = client.open_by_key(sheet_id)

    worksheet = spreadsheet.get_worksheet(0)

    data = worksheet.get_all_values()

    if not data:
        return pd.DataFrame()

    # Find actual header row
    header_index = None

    for i, row in enumerate(data):

        normalized_row = [
            str(cell).strip().replace("\u00a0", " ")
            for cell in row
        ]

        if "Action Item" in normalized_row:
            header_index = i
            break

    if header_index is None:
        raise ValueError(
            "Action Item column not found in Google Sheet."
        )

    headers = [
        str(h).strip().replace("\u00a0", " ")
        for h in data[header_index]
    ]

    valid_columns = [
        (i, h) for i, h in enumerate(headers) if h
    ]

    records = []

    for row in data[header_index + 1:]:

        record = {
            header: row[i].strip() if i < len(row) else ""
            for i, header in valid_columns
        }

        records.append(record)

    df = pd.DataFrame(records)

    if "Action Item" not in df.columns:
        raise ValueError("Action Item column not found.")

    df = df[
        df["Action Item"].astype(str).str.strip() != ""
    ].reset_index(drop=True)

    return df


# ---------------- DATE CONVERSION ----------------

def parse_deadline(value):

    value = str(value).strip()

    if not value:
        return None

    date_formats = [
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%m-%d-%Y",
        "%d %b %Y",
        "%d %B %Y"
    ]

    for fmt in date_formats:

        try:
            return datetime.strptime(value, fmt).date()

        except ValueError:
            continue

    return None


# ---------------- EMAIL HISTORY ----------------

def save_email_history(action_item, recipient, status):

    client = connect_google_sheet()

    spreadsheet = client.open_by_key(
        st.secrets["GOOGLE_SHEET_ID"]
    )

    try:

        history_sheet = spreadsheet.worksheet("Email History")

    except gspread.WorksheetNotFound:

        history_sheet = spreadsheet.add_worksheet(
            title="Email History",
            rows=1000,
            cols=4
        )

        history_sheet.append_row([
            "Timestamp",
            "Action Item",
            "Recipient",
            "Status"
        ])

    timestamp = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%d-%m-%Y %I:%M:%S %p")

    history_sheet.append_row([
        timestamp,
        action_item,
        recipient,
        status
    ])


# ---------------- SEND EMAIL ----------------

def send_action_item_email(row, recipient, app_url, selected_index):

    sender = st.secrets["EMAIL_ADDRESS"]

    password = st.secrets["EMAIL_PASSWORD"]

    action_item = str(row.get("Action Item", ""))

    details = "\n".join(
        f"{column}: {value}"
        for column, value in row.items()
    )

    link = (
        f"{app_url.rstrip('/')}/"
        f"?action_index={selected_index}"
    )

    message = EmailMessage()

    message["Subject"] = (
        f"MAP Action Item Reminder: {action_item}"
    )

    message["From"] = sender

    message["To"] = recipient

    message.set_content(
        f"""Hello,

Please find today's Action Item details below:

{details}

Open MAP Daily Deadline Reminder:

{link}

Regards,
MAP Action Item Reminder
"""
    )

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:

        server.login(sender, password)

        server.send_message(message)


# ---------------- MAIN APPLICATION ----------------

try:

    df = load_action_items()

    if df.empty:

        st.warning("No Action Items found in Google Sheet.")

    else:

        st.success("Google Sheet Connected Successfully!")

        # Check Deadline Date column
        if "Deadline Date" not in df.columns:

            st.error(
                "Deadline Date column not found in Google Sheet."
            )

        else:

            # Convert Deadline Date
            df["Parsed Deadline"] = df["Deadline Date"].apply(
                parse_deadline
            )

            # Filter ONLY today's deadlines
            # All statuses will be included
            today_df = df[
                df["Parsed Deadline"] == today
            ].copy().reset_index(drop=True)

            # Remove helper column
            today_df = today_df.drop(
                columns=["Parsed Deadline"]
            )

            st.subheader(
                f"Action Items Due Today: {len(today_df)}"
            )

            if today_df.empty:

                st.info(
                    "No Action Items have a deadline today."
                )

            else:

                # ---------------- TODAY'S TABLE ----------------

                st.dataframe(
                    today_df,
                    use_container_width=True,
                    hide_index=True
                )

                # ---------------- SELECT ACTION ITEM ----------------

                options = list(range(len(today_df)))

                def format_item(index):

                    return str(
                        today_df.iloc[index]["Action Item"]
                    )

                query_index = st.query_params.get(
                    "action_index", ""
                )

                default_index = 0

                if str(query_index).isdigit():

                    requested_index = int(query_index)

                    if requested_index in options:
                        default_index = requested_index

                selected_index = st.selectbox(
                    "Select Today's Action Item",
                    options=options,
                    index=default_index,
                    format_func=format_item,
                    key="selected_index"
                )

                selected_row = today_df.iloc[selected_index]

                # ---------------- POPUP DETAILS ----------------

                @st.dialog("Action Item Details")
                def show_details():

                    st.subheader(
                        str(selected_row.get("Action Item", ""))
                    )

                    for column, value in selected_row.items():

                        st.write(
                            f"**{column}:** "
                            f"{value if value else 'Not Available'}"
                        )

                    st.divider()

                    st.subheader("Send Details Through Email")

                    recipient = st.text_input(
                        "Recipient Email Address",
                        placeholder="example@gmail.com"
                    )

                    if st.button("Send Email", type="primary"):

                        if not recipient or "@" not in recipient:

                            st.error(
                                "Please enter a valid email address."
                            )

                        else:

                            try:

                                app_url = st.secrets.get(
                                    "APP_URL",
                                    "https://map-popup-notification.streamlit.app"
                                )

                                send_action_item_email(
                                    selected_row,
                                    recipient,
                                    app_url,
                                    selected_index
                                )

                                save_email_history(
                                    str(
                                        selected_row.get("Action Item", "")
                                    ),
                                    recipient,
                                    "Sent"
                                )

                                st.success(
                                    "Email sent successfully!"
                                )

                            except Exception as error:

                                st.error(
                                    f"Email sending failed: {error}"
                                )

                if st.button(
                    "View Details",
                    type="primary"
                ):

                    show_details()

    # ---------------- EMAIL HISTORY ----------------

    st.divider()

    st.subheader("Email Sending History")

    try:

        client = connect_google_sheet()

        spreadsheet = client.open_by_key(
            st.secrets["GOOGLE_SHEET_ID"]
        )

        history_sheet = spreadsheet.worksheet(
            "Email History"
        )

        history_data = history_sheet.get_all_records()

        if history_data:

            st.dataframe(
                pd.DataFrame(history_data),
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info("No emails sent yet.")

    except gspread.WorksheetNotFound:

        st.info(
            "Email History will appear after the first email is sent."
        )

except Exception as error:

    st.error(f"Application Error: {error}")
