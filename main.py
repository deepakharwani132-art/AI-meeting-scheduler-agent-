# ---------------------------------------------------------
# MEETING SCHEDULER AGENT – FIXED VERSION
# Python + Streamlit + Google Calendar + Edit/Delete + Email
# ---------------------------------------------------------

import os, csv, uuid
import streamlit as st
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import smtplib
from email.mime.text import MIMEText

# ---------------- CONFIG ----------------
st.set_page_config("Meeting Scheduler", "📅", layout="wide")

CSV_FILE = "data/meetings.csv"
SERVICE_ACCOUNT_FILE = "data/google_service_account.json"

TZ = ZoneInfo("Asia/Karachi")
HOST_EMAIL = os.environ.get("SMTP_USER")
CALENDAR_ID = os.environ.get("GOOGLE_CALENDAR_ID", "deepakharwani132@gmail.com")

os.makedirs("data", exist_ok=True)

# ---------------- CSV HEADERS ----------------
CSV_FIELDS = [
    "id",
    "topic",
    "date",
    "time",
    "duration",
    "email",
    "phone",
    "calendar_event_id",
    "created_at"
]

# ---------------- GOOGLE CALENDAR ----------------
from google.oauth2 import service_account
from googleapiclient.discovery import build

@st.cache_resource
def get_calendar_service():
    """Initialize Google Calendar service with proper error handling"""
    try:
        # Check if service account file exists
        if not os.path.exists(SERVICE_ACCOUNT_FILE):
            st.error(f"❌ Service account file not found: {SERVICE_ACCOUNT_FILE}")
            st.info("Please download your service account JSON from Google Cloud Console")
            st.stop()
        
        # Load credentials
        creds = service_account.Credentials.from_service_account_file(
            SERVICE_ACCOUNT_FILE,
            scopes=["https://www.googleapis.com/auth/calendar"]
        )
        
        # Build service
        service = build("calendar", "v3", credentials=creds)
        
        # Test the connection
        service.calendarList().list(maxResults=1).execute()
        
        return service
    
    except FileNotFoundError:
        st.error("❌ Service account file not found!")
        st.stop()
    except ValueError as e:
        st.error(f"❌ Invalid service account JSON file: {e}")
        st.info("Please ensure you downloaded the correct JSON file from Google Cloud Console")
        st.stop()
    except Exception as e:
        st.error(f"❌ Authentication failed: {e}")
        st.info("""
        **How to fix this:**
        1. Go to Google Cloud Console
        2. Create a new service account (or use existing)
        3. Download a NEW JSON key file
        4. Replace your current service account file
        5. Make sure the service account has Calendar API access
        6. Share your calendar with the service account email
        """)
        st.stop()

# Initialize calendar service
try:
    calendar_service = get_calendar_service()
except:
    st.error("Failed to initialize calendar service")
    st.stop()

# ---------------- EMAIL ----------------
def send_email(to_email, subject, body):
    """Send email with error handling"""
    try:
        if not HOST_EMAIL or not os.environ.get("SMTP_PASS"):
            st.warning("Email credentials not configured")
            return
        
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = HOST_EMAIL
        msg["To"] = to_email

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(HOST_EMAIL, os.environ.get("SMTP_PASS"))
            server.send_message(msg)
    except Exception as e:
        st.warning(f"Email failed: {e}")

# ---------------- CSV STORAGE ----------------
def load_meetings():
    """Load meetings from CSV file"""
    if os.path.exists(CSV_FILE):
        try:
            with open(CSV_FILE, newline="", encoding="utf-8") as f:
                meetings = list(csv.DictReader(f))
                for m in meetings:
                    for field in CSV_FIELDS:
                        m.setdefault(field, "60" if field == "duration" else "")
                return meetings
        except Exception as e:
            st.warning(f"Error loading meetings: {e}")
            return []
    return []

def save_meetings(meetings):
    """Save meetings to CSV file"""
    try:
        with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            writer.writeheader()
            for m in meetings:
                for field in CSV_FIELDS:
                    m.setdefault(field, "")
                writer.writerow(m)
    except Exception as e:
        st.error(f"Error saving meetings: {e}")

# ---------------- CONFLICT CHECK ----------------
def has_conflict(start, end, exclude_event_id=None):
    """Check for scheduling conflicts"""
    try:
        events = calendar_service.events().list(
            calendarId=CALENDAR_ID,
            timeMin=start.isoformat(),
            timeMax=end.isoformat()
        ).execute().get("items", [])
    except Exception as e:
        st.warning(f"Could not check Google Calendar conflicts: {e}")
        events = []

    meetings = load_meetings()
    for m in meetings:
        try:
            m_start = datetime.combine(
                datetime.fromisoformat(m["date"]),
                datetime.strptime(m["time"], "%H:%M").time()
            ).replace(tzinfo=TZ)

            m_end = m_start + timedelta(minutes=int(m.get("duration", 60)))

            if exclude_event_id and m.get("calendar_event_id") == exclude_event_id:
                continue

            if start < m_end and end > m_start:
                return True
        except:
            continue

    return start < datetime.now(TZ) or len(events) > 0

# ---------------- LOGIN ----------------
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    st.header("🔒 Login Required")
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        groq_api_key = st.text_input("Groq API Key", type="password")
        submit = st.form_submit_button("Login")

    if submit:
        if username == "deepak" and password == "12345" and groq_api_key.strip():
            st.session_state.logged_in = True
            st.session_state.groq_api_key = groq_api_key
            st.success("✅ Logged in successfully")
            st.rerun()
        else:
            st.error("❌ Invalid credentials")

# ---------------- MAIN APP ----------------
else:
    st.title("📅 Meeting Scheduler")

    # -------- CREATE MEETING --------
    with st.form("meeting_form"):
        col1, col2 = st.columns(2)
        with col1:
            date = st.date_input("Meeting Date")
            time = st.time_input("Meeting Time")
        with col2:
            topic = st.text_input("Meeting Topic")
            duration = st.selectbox("Duration (minutes)", [30, 60])

        name = st.text_input("Name")
        email = st.text_input("Email")
        phone = st.text_input("Phone / WhatsApp Number")
        submit = st.form_submit_button("Create Meeting")

    if submit:
        try:
            start_dt = datetime.combine(date, time).replace(tzinfo=TZ)
            end_dt = start_dt + timedelta(minutes=duration)

            if has_conflict(start_dt, end_dt):
                st.error("❌ Time slot already booked or in the past")
                st.stop()

            event = calendar_service.events().insert(
                calendarId=CALENDAR_ID,
                body={
                    "summary": topic,
                    "start": {"dateTime": start_dt.isoformat(), "timeZone": str(TZ)},
                    "end": {"dateTime": end_dt.isoformat(), "timeZone": str(TZ)}
                }
            ).execute()

            meetings = load_meetings()
            meetings.append({
                "id": str(uuid.uuid4()),
                "topic": topic,
                "date": date.isoformat(),
                "time": time.strftime("%H:%M"),
                "duration": str(duration),
                "email": email,
                "phone": phone,
                "calendar_event_id": event["id"],
                "created_at": datetime.now(TZ).isoformat()
            })

            save_meetings(meetings)

            send_email(email, "Meeting Confirmed with Deepak Kumar Harwani",
                       f"""Hello, 

Your meeting has been scheduled successfully with Deepak Kumar Harwani.
Here are the details: 

📌 Topic: {topic}
📅 Date: {date}
⏰ Time: {time.strftime('%H:%M')}
⏳ Duration: {duration} minutes

Regards,
Deepak Kumar Harwani
{HOST_EMAIL}
""")

            send_email(HOST_EMAIL, f"New Meeting Scheduled with {name}",
                       f"""New meeting scheduled with {name}.

📌 Topic: {topic}
📅 Date: {date}
⏰ Time: {time}
⏳ Duration: {duration} minutes
👤 Attendee: {email}
📞 Phone: {phone}
""")

            st.success("✅ Meeting created successfully")
            st.rerun()
        
        except Exception as e:
            st.error(f"❌ Error creating meeting: {e}")

    # -------- VIEW / EDIT / DELETE / LOGOUT --------
    st.header("📌 Scheduled Meetings")
    meetings = load_meetings()

    if meetings:
        labels = [f"{m['date']} {m['time']} - {m['topic']} ({m['email']})" for m in meetings]
        selected = st.selectbox("Select meeting", labels)
        meeting = meetings[labels.index(selected)]

        col1, col2, col3 = st.columns(3)

        # ------------------ EDIT ------------------
        with col1:
            if st.button("✏️ Edit"):
                st.session_state.edit_id = meeting["id"]

        # ------------------ DELETE ------------------
        with col2:
            if st.button("🗑️ Delete"):
                try:
                    calendar_service.events().delete(
                        calendarId=CALENDAR_ID,
                        eventId=meeting["calendar_event_id"]
                    ).execute()
                except Exception as e:
                    st.warning(f"Could not delete from calendar: {e}")

                meetings = [m for m in meetings if m["id"] != meeting["id"]]
                save_meetings(meetings)

                send_email(meeting["email"], "🗑️ Your Meeting Has Been Cancelled",
                           f"""Hello,

We would like to inform you that your meeting has been CANCELLED.
Please find the details below:

📌 Topic: {meeting['topic']}
📅 Date: {meeting['date']}
⏰ Time: {meeting['time']}
⏳ Duration: {meeting['duration']} minutes

If you believe this cancellation was made in error or need assistance,
please contact us.

Best regards,
Deepak Kumar Harwani
{HOST_EMAIL}
""")

                send_email(HOST_EMAIL, "🗑️ Meeting Cancelled Notification",
                           f"""Hello Deepak,

A meeting has been CANCELLED. Below are the details:

📌 Topic: {meeting['topic']}
📅 Date: {meeting['date']}
⏰ Time: {meeting['time']}
⏳ Duration: {meeting['duration']} minutes

👤 Client Email: {meeting['email']}
📞 Phone / WhatsApp: {meeting.get('phone', '')}

Best regards,
Meeting Scheduler System""")

                st.success("✅ Meeting deleted")
                st.rerun()

        # ------------------ LOGOUT ------------------
        with col3:
            if st.button("🚪 Logout"):
                for key in list(st.session_state.keys()):
                    del st.session_state[key]
                st.rerun()

        # ------------------ EDIT FORM ------------------
        if "edit_id" in st.session_state:
            m = next(x for x in meetings if x["id"] == st.session_state.edit_id)

            st.subheader("✏️ Edit Meeting")
            with st.form("edit_form"):
                new_date = st.date_input("Date", datetime.fromisoformat(m["date"]))
                new_time = st.time_input("Time", datetime.strptime(m["time"], "%H:%M").time())
                new_topic = st.text_input("Topic", m["topic"])
                new_email = st.text_input("Email", m["email"])
                new_phone = st.text_input("Phone", m["phone"])
                new_duration = st.selectbox("Duration", [30, 60], index=0 if m.get("duration") == "30" else 1)

                if st.form_submit_button("Save"):
                    try:
                        start = datetime.combine(new_date, new_time).replace(tzinfo=TZ)
                        end = start + timedelta(minutes=new_duration)

                        if has_conflict(start, end, m.get("calendar_event_id")):
                            st.error("❌ Conflict detected")
                            st.stop()

                        calendar_service.events().update(
                            calendarId=CALENDAR_ID,
                            eventId=m["calendar_event_id"],
                            body={
                                "summary": new_topic,
                                "start": {"dateTime": start.isoformat(), "timeZone": str(TZ)},
                                "end": {"dateTime": end.isoformat(), "timeZone": str(TZ)}
                            }
                        ).execute()

                        m.update({
                            "date": new_date.isoformat(),
                            "time": new_time.strftime("%H:%M"),
                            "topic": new_topic,
                            "email": new_email,
                            "phone": new_phone,
                            "duration": str(new_duration)
                        })

                        save_meetings(meetings)

                        send_email(new_email, "✏️ Your Meeting Has Been Updated",
                                   f"""Hello,

This is to inform you that your meeting has been successfully UPDATED.
Please review the revised details below:

📌 Topic: {new_topic}
📅 Date: {new_date}
⏰ Time: {new_time.strftime('%H:%M')}
⏳ Duration: {new_duration} minutes

Best regards,
Deepak Kumar Harwani
{HOST_EMAIL}
""")

                        send_email(HOST_EMAIL, "✏️ Meeting Updated Notification",
                                   f"""Hello Deepak,

A meeting has been UPDATED. Please find the revised details below:

📌 Topic: {new_topic}
📅 Date: {new_date}
⏰ Time: {new_time.strftime('%H:%M')}
⏳ Duration: {new_duration} minutes

👤 Client Email: {new_email}
📞 Phone / WhatsApp: {new_phone}

Best regards,
Meeting Scheduler System
""")

                        st.success("✅ Meeting updated successfully")
                        del st.session_state.edit_id
                        st.rerun()
                    
                    except Exception as e:
                        st.error(f"❌ Error updating meeting: {e}")
    else:
        st.info("No meetings scheduled yet")