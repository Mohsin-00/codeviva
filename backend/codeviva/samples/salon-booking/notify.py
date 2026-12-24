import os

import requests
from database import one

SMS_URL = "https://sms.example.com/send"


def send_sms(customer_id, begins):
    customer = one("SELECT name, phone FROM customers WHERE id = ?", (customer_id,))
    text = f"Dear {customer['name']}, your time at the salon is {begins}."
    try:
        requests.post(SMS_URL, json={"to": customer["phone"], "text": text, "key": os.getenv("SMS_KEY")})
    except:
        pass
