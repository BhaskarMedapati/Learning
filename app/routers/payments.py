# app/routers/payments.py

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import date, datetime, timedelta

from database import get_db

from app.models.models import (
    Payment,
    Subscription,
    EMIData,EMIPolicy,
    Credits
)

from app.schemas.schemas import (
    PaymentCreate,
    PaymentOut,
    PaymentType,
    PaymentStatus,
    SubscriptionStatus
)


router = APIRouter( prefix="/payments",tags=["Payments"])

#--------------- PAYMENT ID GENERATOR -----------------
def _generate_next_payment_id(db: Session, padding: int = 6):

    prefix = "PAY"
    total_length = len(prefix) + padding

    last = (
        db.query(Payment.payment_id)
        .filter(Payment.payment_id.like(f"{prefix}%"))
        .filter(func.length(Payment.payment_id) == total_length)
        .order_by(Payment.payment_id.desc())
        .first()
    )

    if not last:
        return f"{prefix}{1:0{padding}d}"

    last_id = last[0]
    numeric_part = last_id[len(prefix):]

    if not numeric_part.isdigit():
        return f"{prefix}{1:0{padding}d}"

    return f"{prefix}{int(numeric_part)+1:0{padding}d}"

#--------------------EMIdata ID GENERATOR---------------------------
def _generate_next_emi_id(db: Session, padding: int = 6):

    prefix = "EMI"
    total_length = len(prefix) + padding

    last = (
        db.query(EMIData.emi_id)
        .filter(EMIData.emi_id.like(f"{prefix}%"))
        .filter(func.length(EMIData.emi_id) == total_length)
        .order_by(EMIData.emi_id.desc())
        .first()
    )

    if not last:
        return f"{prefix}{1:0{padding}d}"

    last_id = last[0]
    numeric_part = last_id[len(prefix):]

    if not numeric_part.isdigit():
        return f"{prefix}{1:0{padding}d}"

    return f"{prefix}{int(numeric_part)+1:0{padding}d}"


#-------------- VALIDATE SUBSCRIPTION --------------------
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

#------------------ PREPAID VALIDATION --------------------
def _validate_prepaid_payment(subscription, payload):

    if payload.emi_number is not None:
        raise HTTPException(
            status_code=400,
            detail="EMI number should not be provided for PREPAID payment."
        )

    expected_amount = subscription.calculated_price

    if payload.paid_amount != expected_amount:
        raise HTTPException(
            status_code=400,
            detail=f"Incorrect payment amount. Expected {expected_amount}."
        )

#-------------------------------------------------------------------------
def resolve_emi_policy(db: Session, subscription_id: str, plan_id: str):

    # 1️⃣ subscription policy
    policy = db.query(EMIPolicy).filter(
        EMIPolicy.subscription_id == subscription_id,
        EMIPolicy.is_active == True
    ).first()

    if policy:
        return policy

    # 2️⃣ plan policy
    policy = db.query(EMIPolicy).filter(
        EMIPolicy.plan_id == plan_id,
        EMIPolicy.subscription_id == None,
        EMIPolicy.is_active == True
    ).first()

    if policy:
        return policy

    # 3️⃣ global policy
    policy = db.query(EMIPolicy).filter(
        EMIPolicy.subscription_id == None,
        EMIPolicy.plan_id == None,
        EMIPolicy.is_active == True
    ).first()

    if policy:
        return policy

    raise HTTPException(
        status_code=404,
        detail="No EMI policy found. Please contact support team."
    )

#------------------------------------------------------------------
def generate_emi_schedule(db: Session, subscription, policy, installments):

    today = date.today()

    for inst in installments:

        percentage = inst["percentage"]
        emi_number = inst["emi_number"]
        credits = inst["credits"]

        emi_amount = (Decimal(percentage) / Decimal(100)) * subscription.calculated_price

        due_date = today + timedelta(days=policy.emi_gap_days * (emi_number - 1))

        emi = EMIData(
            emi_id=_generate_next_emi_id(db),

            subscription_id=subscription.subscription_id,
            sub_id=subscription.sub_id,

            emi_number=emi_number,
            emi_amount=emi_amount,

            due_date=due_date,

            release_resume_credits=credits.get("resume", 0),
            release_job_post_credits=credits.get("job_posts", 0),
            release_login_credits=credits.get("logins", 0)
        )

        db.add(emi)
        
#----------------------------------------------------------------
def ensure_emi_schedule(db: Session, subscription):

    existing = db.query(EMIData).filter(
        EMIData.subscription_id == subscription.subscription_id
    ).first()

    if existing:
        return

    policy = resolve_emi_policy(
        db,
        subscription.subscription_id,
        subscription.plan_id
    )

    installments = policy.installments_json.get("installments")

    if not installments:
        raise HTTPException(
            status_code=400,
            detail="Invalid EMI policy structure."
        )
    generate_emi_schedule(db, subscription, policy, installments)
    # generate_emi_schedule(db, subscription, installments)        

#-------------------- EMI VALIDATION --------------------
def _validate_emi_payment(db: Session, subscription_id: str, payload):

    if payload.emi_number is None:
        raise HTTPException(
            status_code=400,
            detail="emi_number is required for EMI payment."
        )

    emi = db.query(EMIData).filter(
        EMIData.subscription_id == subscription_id,
        EMIData.emi_number == payload.emi_number
    ).first()

    if not emi:
        raise HTTPException(
            status_code=404,
            detail=f"EMI installment {payload.emi_number} not found."
        )

    # NEW SAFETY CHECK
    if emi.payment_id:
        raise HTTPException(
            status_code=400,
            detail=f"Payment already exists for EMI installment {payload.emi_number}."
        )

    if emi.emi_status == "PAID":
        raise HTTPException(
            status_code=400,
            detail=f"EMI installment {payload.emi_number} already paid."
        )

    if payload.paid_amount != emi.emi_amount:
        raise HTTPException(
            status_code=400,
            detail=f"Incorrect EMI amount. Expected {emi.emi_amount}."
        )

    return emi

#--------------- CREDIT RELEASE -------------------------------
def _release_emi_credits(db: Session, subscription, emi):

    credits = db.query(Credits).filter(
        Credits.subscription_id == subscription.subscription_id
    ).first()

    if not credits:

        credits = Credits(
            credits_id=f"CR{subscription.subscription_id}",
            subscription_id=subscription.subscription_id,
            sub_id=subscription.sub_id,
            plan_id=subscription.plan_id
        )

        db.add(credits)

    credits.total_resume_credits += emi.release_resume_credits
    credits.total_job_post_credits += emi.release_job_post_credits
    credits.total_login_credits += emi.release_login_credits


#-----------------PREPAID PAYMENT --------------------
@router.post("/prepaid", response_model=PaymentOut)
def prepaid_payment(
    payload: PaymentCreate,
    db: Session = Depends(get_db)
):

    subscription = _get_subscription(db, payload.subscription_id)

    _validate_prepaid_payment(subscription, payload)

    payment = Payment(

        payment_id=_generate_next_payment_id(db),

        subscription_id=payload.subscription_id,
        #sub_id = payload.sub_id,

        paid_amount=payload.paid_amount,
        currency=payload.currency,

        payment_type=PaymentType.PREPAID,
        payment_mode=payload.payment_mode,

        payment_status=PaymentStatus.SUCCESS,
        payment_date=datetime.utcnow()
    )

    subscription.subscription_status = SubscriptionStatus.SUBSCRIPTION_PAID

    db.add(payment)
    db.commit()
    db.refresh(payment)

    return payment

#----------------- EMI PAYMENT --------------------
@router.post("/emi", response_model=PaymentOut)
def emi_payment(
    payload: PaymentCreate,
    db: Session = Depends(get_db)
):

    subscription = _get_subscription(db, payload.subscription_id)
    if not subscription.plan.is_emi_allowed:
        raise HTTPException(
            status_code=400,
            detail=f"EMI payments are not allowed for plan {subscription.plan_id}."
        )
    
    ensure_emi_schedule(db, subscription)
    emi = _validate_emi_payment(db, payload.subscription_id, payload)

    payment = Payment(

        payment_id=_generate_next_payment_id(db),

        subscription_id=payload.subscription_id,
        # sub_id=payload.sub_id,

        paid_amount=payload.paid_amount,
        currency=payload.currency,

        payment_type=PaymentType.EMI,
        payment_mode=payload.payment_mode,

        emi_number=payload.emi_number,

        payment_status=PaymentStatus.SUCCESS,
        payment_date=datetime.utcnow()
    )

    emi.payment_id = payment.payment_id
    emi.paid_amount = payload.paid_amount
    emi.paid_date = datetime.utcnow()
    emi.emi_status = "PAID"

    subscription.subscription_status = SubscriptionStatus.SUBSCRIPTION_PAID

    _release_emi_credits(db, subscription, emi)

    db.add(payment)
    db.commit()
    db.refresh(payment)

    return payment