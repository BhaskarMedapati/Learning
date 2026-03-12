
# app/routers/credits.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Dict, Any

from database import get_db

from app.models.models import Credits, Subscription
from app.schemas.schemas import CreditsOut


router = APIRouter(
    prefix="/credits",
    tags=["Credits"]
)

# ---------------------------------------------------------
# HELPER: GET SUBSCRIPTION
# ---------------------------------------------------------

def _get_subscription(db: Session, subscription_id: str):

    subscription = db.query(Subscription).filter(
        Subscription.subscription_id == subscription_id
    ).first()

    if not subscription:
        raise HTTPException(
            status_code=404,
            detail="Subscription not found."
        )

    return subscription


# ---------------------------------------------------------
# HELPER: GET CREDITS RECORD
# ---------------------------------------------------------

def _get_credits_record(db: Session, subscription_id: str):

    credits = db.query(Credits).filter(
        Credits.subscription_id == subscription_id
    ).first()

    if not credits:
        raise HTTPException(
            status_code=404,
            detail="Credits record not found for this subscription."
        )

    return credits


# ---------------------------------------------------------
# HELPER: COMPUTE CREDIT BALANCE
# ---------------------------------------------------------

def _calculate_balance(credits: Credits) -> Dict[str, int]:

    return {
        "resume": credits.total_resume_credits - credits.used_resume_credits,
        "job_posts": credits.total_job_post_credits - credits.used_job_post_credits,
        "logins": credits.total_login_credits - credits.used_login_credits
    }


# ---------------------------------------------------------
# HELPER: VALIDATE CREDIT USAGE
# ---------------------------------------------------------

def _validate_usage(balance: Dict[str, int], requested: Dict[str, int]):

    for credit_type, amount in requested.items():

        if amount <= 0:
            raise HTTPException(
                status_code=400,
                detail=f"{credit_type} usage must be greater than 0."
            )

        if credit_type not in balance:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid credit type '{credit_type}'."
            )

        if amount > balance[credit_type]:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient {credit_type} credits. Available: {balance[credit_type]}"
            )


# ---------------------------------------------------------
# GET CREDIT BALANCE
# ---------------------------------------------------------

@router.get("/{subscription_id}", response_model=CreditsOut)
def get_credit_balance(
    subscription_id: str,
    db: Session = Depends(get_db)
):

    _get_subscription(db, subscription_id)

    credits = _get_credits_record(db, subscription_id)

    return credits


# ---------------------------------------------------------
# GET CREDIT BALANCE (COMPUTED)
# ---------------------------------------------------------

@router.get("/{subscription_id}/balance")
def get_credit_balance_summary(
    subscription_id: str,
    db: Session = Depends(get_db)
):

    _get_subscription(db, subscription_id)

    credits = _get_credits_record(db, subscription_id)

    balance = _calculate_balance(credits)

    return {
        "subscription_id": subscription_id,
        "balance": balance
    }


# ---------------------------------------------------------
# USE CREDITS
# ---------------------------------------------------------

@router.post("/use")
def use_credits(
    subscription_id: str,
    usage: Dict[str, int],
    db: Session = Depends(get_db)
):

    subscription = _get_subscription(db, subscription_id)

    if subscription.subscription_status != "ACCOUNT_ACTIVE":
        raise HTTPException(
            status_code=400,
            detail="Credits cannot be used until subscription is active."
        )

    credits = _get_credits_record(db, subscription_id)

    balance = _calculate_balance(credits)

    _validate_usage(balance, usage)

    # Apply usage dynamically
    for credit_type, amount in usage.items():

        used_column = f"used_{credit_type}_credits"

        if not hasattr(credits, used_column):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid credit type '{credit_type}'."
            )

        current_value = getattr(credits, used_column)

        setattr(credits, used_column, current_value + amount)

    db.commit()
    db.refresh(credits)

    return {
        "message": "Credits used successfully.",
        "remaining": _calculate_balance(credits)
    }


# ---------------------------------------------------------
# ADMIN CREDIT ADJUSTMENT
# ---------------------------------------------------------

@router.post("/admin-adjust")
def adjust_credits(
    subscription_id: str,
    adjustment: Dict[str, int],
    db: Session = Depends(get_db)
):

    credits = _get_credits_record(db, subscription_id)

    for credit_type, amount in adjustment.items():

        column = f"total_{credit_type}_credits"

        if not hasattr(credits, column):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid credit type '{credit_type}'."
            )

        current_value = getattr(credits, column)

        new_value = current_value + amount

        if new_value < 0:
            raise HTTPException(
                status_code=400,
                detail=f"{credit_type} credits cannot become negative."
            )

        setattr(credits, column, new_value)

    db.commit()
    db.refresh(credits)

    return {
        "message": "Credits adjusted successfully.",
        "updated_balance": _calculate_balance(credits)
    }


# ---------------------------------------------------------
# RESET USED CREDITS (ADMIN UTILITY)
# ---------------------------------------------------------

@router.post("/reset-usage/{subscription_id}")
def reset_credit_usage(
    subscription_id: str,
    db: Session = Depends(get_db)
):

    credits = _get_credits_record(db, subscription_id)

    credits.used_resume_credits = 0
    credits.used_job_post_credits = 0
    credits.used_login_credits = 0

    db.commit()
    db.refresh(credits)

    return {
        "message": "Credit usage reset successfully."
    }