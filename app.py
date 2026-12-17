
import streamlit as st
import gspread
import pandas as pd
from google.oauth2.service_account import Credentials
from streamlit_autorefresh import st_autorefresh

st.set_page_config(
    page_title="MAP Action Item Tracker",
    layout="wide"
)

st.title("MAP Action Item Tracker")

# Refresh data every 30 seconds
st_autorefresh(interval=30000, key="refresh")

# Connect to Google Sheet
@st.cache_resource
def connect_google_sheet():
    credentials = Credentials.from_service_account_info(
        st.secrets["gcp_service_account"],
        scopes=[
            "https://www.googleapis.com/auth/spreadsheets.readonly"
        ]
    )
    client = gspread.authorize(credentials)
    return client

try:
    client = connect_google_sheet()

    sheet_id = st.secrets["GOOGLE_SHEET_ID"]
    spreadsheet = client.open_by_key(sheet_id)
    worksheet = spreadsheet.get_worksheet(0)

    # Read latest sheet data
    data = worksheet.get_all_values()

    headers = data[0]
    rows = data[1:]

    df = pd.DataFrame(rows, columns=headers)

    # Remove completely empty rows
    df = df.dropna(how="all")
    df = df[
        df["Action Item"].astype(str).str.strip() != ""
    ]

    st.success("Google Sheet Connected Successfully!")

    st.subheader("Action Items")
    st.dataframe(df, use_container_width=True)

    # Select an action item
    selected_item = st.selectbox(
        "Select Action Item",
        df["Action Item"].tolist()
    )

    if st.button("View Details"):
        row = df[df["Action Item"] == selected_item].iloc[0]

        @st.dialog("Action Item Details")
        def show_details():
            for column in headers:
                if column in row.index:
                    st.write(f"**{column}:** {row[column]}")

        show_details()

except Exception as e:
    st.error(f"Connection Error: {e}")

