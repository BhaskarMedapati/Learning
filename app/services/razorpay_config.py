
#app/services/razorpay_config.py

import razorpay
import os
from dotenv import load_dotenv

load_dotenv()
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")

print(RAZORPAY_KEY_ID)
print(RAZORPAY_KEY_SECRET)

if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
    raise ValueError("Razorpay keys not found in environment variables")

def get_razorpay_client():
    """
    Returns initialized Razorpay client
    """
    return razorpay.Client(
        auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET)
    )