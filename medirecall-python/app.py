import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env'))
from flask import Flask, render_template, request, redirect
import sqlite3
from datetime import datetime
from dateutil.relativedelta import relativedelta
from datetime import timedelta

# APScheduler & Twilio imports
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.cron import CronTrigger
from twilio.rest import Client

# Use this line to replace: app = Flask(__name__)
base_dir = os.path.dirname(os.path.dirname(__file__))
app = Flask(__name__, template_folder=os.path.join(base_dir, 'templates'))

# Twilio credentials
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "YOUR_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "YOUR_AUTH_TOKEN")
TWILIO_NUMBER = os.getenv("TWILIO_NUMBER", "+1234567890")

client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

# APScheduler setup
scheduler = BackgroundScheduler()
scheduler.start()

# Helper to format phone number to E.164
def format_phone_number(phone):
    # Remove any spaces, dashes, or parentheses
    clean_phone = "".join(filter(str.isdigit, phone))
    
    # If it doesn't start with +, assume +91 (India) if it's 10 digits
    if not phone.startswith("+"):
        if len(clean_phone) == 10:
            return f"+91{clean_phone}"
        return f"+{clean_phone}"
    return f"+{clean_phone}"

# Function to send SMS
def send_notification(name, phone, next_visit, patient_id=None, is_reminder=True):
    if is_reminder:
        message_body = f"Hello {name}, this is a reminder that your next visit is scheduled for {next_visit}."
    else:
        message_body = f"Hello {name}, your appointment at MediRecall is confirmed. Your next visit is scheduled for {next_visit}."
        
    try:
        client.messages.create(
            body=message_body,
            from_=TWILIO_NUMBER,
            to=phone
        )
        msg_type = "Reminder" if is_reminder else "Confirmation"
        print(f"{msg_type} sent to {name} ({phone})")
        
        # Only update the database if it's a reminder
        if is_reminder and patient_id:
            conn = get_db_connection()
            conn.execute("UPDATE patients SET reminder_sent = 1 WHERE id = ?", (patient_id,))
            conn.commit()
            conn.close()
            
    except Exception as e:
        print(f"Failed to send {('reminder' if is_reminder else 'confirmation')} to {name}: {e}")

# Daily task to check and send reminders
def check_and_send_reminders():
    print(f"Running daily reminder check at {datetime.now()}")
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    
    conn = get_db_connection()
    patients = conn.execute(
        "SELECT * FROM patients WHERE next_visit = ? AND reminder_sent = 0", 
        (tomorrow,)
    ).fetchall()
    
    for patient in patients:
        send_notification(patient["name"], patient["phone"], patient["next_visit"], patient["id"])
    
    conn.close()

# Database connection
def get_db_connection():
    db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "patients.db")
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

# Initialize database
def init_db():
    conn = get_db_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            phone TEXT,
            visit_date TEXT,
            next_visit TEXT,
            reminder_sent INTEGER DEFAULT 0
        )
    """)
    
    # Simple migration to add column if it doesn't exist
    try:
        conn.execute("ALTER TABLE patients ADD COLUMN reminder_sent INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        # Column already exists
        pass
        
    conn.commit()
    conn.close()

init_db()

# Flask route
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        try:
            name = request.form["name"]
            phone = format_phone_number(request.form["phone"])
            visit_date = request.form["visit_date"]
            months = int(request.form["months"])

            # Calculate the next visit
            visit_dt = datetime.strptime(visit_date, "%Y-%m-%d")
            next_visit = visit_dt + relativedelta(months=months)

            # Save patient to DB
            conn = get_db_connection()
            cursor = conn.execute(
                "INSERT INTO patients (name, phone, visit_date, next_visit, reminder_sent) VALUES (?, ?, ?, ?, ?)",
                (name, phone, visit_date, str(next_visit.date()), 0),
            )
            patient_id = cursor.lastrowid
            conn.commit()
            conn.close()

            # Send immediate confirmation SMS
            send_notification(name, phone, str(next_visit.date()), patient_id=patient_id, is_reminder=False)

        except Exception as e:
            print(f"Error saving to DB: {e}")

        return redirect("/")

    # GET request
    conn = get_db_connection()
    patients = conn.execute("SELECT * FROM patients ORDER BY next_visit ASC").fetchall()
    conn.close()

    return render_template("index.html", patients=patients)

if __name__ == "__main__":
    # Schedule daily check at 4 AM
    scheduler.add_job(
        func=check_and_send_reminders,
        trigger=CronTrigger(hour=4, minute=0),
        id="daily_reminder_job",
        replace_existing=True
    )
    port = int(os.environ.get("PORT", 5000))  # Use Render's PORT or default 5000
    app.run(host="0.0.0.0", port=port, debug=False)
