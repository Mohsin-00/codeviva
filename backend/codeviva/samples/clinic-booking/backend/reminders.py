import smtplib
from email.message import EmailMessage

from db import fetch_one

SENDER = "clinic@example.com"


def send_reminder(patient_id, starts_at):
    patient = fetch_one("SELECT name, email FROM patients WHERE id = ?", (patient_id,))
    message = EmailMessage()
    message["From"] = SENDER
    message["To"] = patient["email"]
    message["Subject"] = "Your appointment"
    message.set_content(f"Hello {patient['name']}, your appointment is at {starts_at}.")
    try:
        with smtplib.SMTP("localhost", 25, timeout=5) as server:
            server.send_message(message)
    except Exception as error:
        print("could not send mail", error)
