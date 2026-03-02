import os
import sys
from dotenv import load_dotenv
from twilio.rest import Client

# Load .env
load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

def test_sms():
    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    twilio_number = os.getenv("TWILIO_NUMBER")
    
    if "YOUR_" in str(account_sid) or not account_sid:
        print("Error: Please update the .env file with your actual Twilio credentials.")
        return

    target_number = input("Enter your mobile number to receive the test SMS (with country code, e.g., +91...): ")
    
    try:
        client = Client(account_sid, auth_token)
        message = client.messages.create(
            body="MediRecall: This is a test SMS to verify your Twilio configuration.",
            from_=twilio_number,
            to=target_number
        )
        print(f"Success! Message SID: {message.sid}")
    except Exception as e:
        print(f"Failed to send SMS: {e}")

if __name__ == "__main__":
    test_sms()
