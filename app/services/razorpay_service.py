#app/services/razorpay_service.py

from app.services.razorpay_config import get_razorpay_client
from fastapi import HTTPException
from dotenv import load_dotenv
import razorpay
import os

load_dotenv()

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")

def get_razorpay_client():
    """
    Returns initialized Razorpay client
    """
    return razorpay.Client(
        auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

def create_razorpay_order(amount: float, currency: str = "INR", receipt: str = None):
    """
    Create Razorpay order
    Razorpay expects amount in paise
    """

    client = get_razorpay_client()

    try:
        order = client.order.create({
            "amount": int(amount * 100),  # convert to paise
            "currency": currency,
            "receipt": receipt,
            "payment_capture": 1
        })

        return order

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create Razorpay order: {str(e)}"
        )


def verify_razorpay_payment(order_id: str, payment_id: str, signature: str):
    """
    Verify Razorpay payment signature
    """

    client = get_razorpay_client()

    try:
        client.utility.verify_payment_signature({
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature
        })

        return True

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Payment verification failed."
        )