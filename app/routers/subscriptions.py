# app/routers/subscriptions.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from datetime import date, timedelta
from decimal import Decimal

from database import get_db

from app.models.models import (
    Subscription,
    Plan,
    CreditPricing
)

from app.schemas.schemas import ( AdminSubscriptionCreate, SubscriptionCreate, SubscriptionOut,SubscriptionStatus)

from app.services.razorpay_service import create_razorpay_order
from app.services.razorpay_config import RAZORPAY_KEY_ID


router = APIRouter(prefix="/subscriptions",tags=["Subscriptions"])


# ------------------ HELPERS ----------------------------

def decimal_to_float(data):

    if isinstance(data, Decimal):
        return float(data)

    if isinstance(data, dict):
        return {k: decimal_to_float(v) for k, v in data.items()}

    if isinstance(data, list):
        return [decimal_to_float(v) for v in data]

    return data


# CREDIT VALIDATION
def validate_credit_selection(plan, resume, job_posts, logins):

    options = plan.credit_structure

    resume_allowed = options["resume"]
    job_allowed = options["job_posts"]
    login_allowed = options["logins"]

    errors = []

    if resume not in resume_allowed:
        errors.append(f"Resume credits must be one of {resume_allowed}")

    if job_posts not in job_allowed:
        errors.append(f"Job post credits must be one of {job_allowed}")

    if logins not in login_allowed:
        errors.append(f"Login credits must be one of {login_allowed}")

    if errors:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Invalid credit selection.",
                "allowed_values": {
                    "resume": resume_allowed,
                    "job_posts": job_allowed,
                    "logins": login_allowed
                },
                "errors": errors
            }
        )


# PRICING RESOLUTION
def resolve_pricing(db: Session, plan_id, credit_type):

    today = date.today()

    pricing = db.query(CreditPricing).filter(
        CreditPricing.plan_id == plan_id,
        CreditPricing.credit_type == credit_type,
        CreditPricing.is_active == True,
        CreditPricing.effective_from <= today,
        or_(
            CreditPricing.effective_to == None,
            CreditPricing.effective_to >= today
        )
    ).first()

    if not pricing:

        pricing = db.query(CreditPricing).filter(
            CreditPricing.plan_id == None,
            CreditPricing.credit_type == credit_type,
            CreditPricing.is_active == True,
            CreditPricing.effective_from <= today,
            or_(
                CreditPricing.effective_to == None,
                CreditPricing.effective_to >= today
            )
        ).first()

    if not pricing:
        raise HTTPException(
            status_code=400,
            detail=f"No active pricing found for {credit_type}."
        )

    return pricing.rate_per_credit


def validate_subscriber_exists(db: Session, sub_id: str):
    """
    Validate whether the given sub_id belongs to a Tenant or Franchise.
    """
    # if we dont want to add query check for Tenant.is_active/Franchise.is_active = True, then remove  related query check for is_active 

    from app.models.models import Tenant, Franchise

    tenant = db.query(Tenant).filter(
        Tenant.tenant_id == sub_id,
        Tenant.is_active == True
    ).first()

    franchise = db.query(Franchise).filter(
        Franchise.franchise_id == sub_id,
        Franchise.is_active == True
    ).first()

    if not tenant and not franchise:
        raise HTTPException(
            status_code=404,
            detail=f"No active Tenant or Franchise found with ID '{sub_id}'. Please verify the ID." 
        )

    return tenant or franchise

# -------------------------ID GENERATOR ----------------------

def _generate_next_subscription_id(db: Session, padding: int = 6):

    prefix = "SUB"
    total_length = len(prefix) + padding

    last = (
        db.query(Subscription.subscription_id)
        .filter(Subscription.subscription_id.like(f"{prefix}%"))
        .filter(func.length(Subscription.subscription_id) == total_length)
        .order_by(Subscription.subscription_id.desc())
        .first()
    )

    if not last:
        return f"{prefix}{1:0{padding}d}"

    last_id = last[0]
    numeric_part = last_id[len(prefix):]

    if not numeric_part.isdigit():
        return f"{prefix}{1:0{padding}d}"

    return f"{prefix}{int(numeric_part) + 1:0{padding}d}"

# ----------------------------------------------------------------------------------------------
# PRICE PREVIEW
@router.post("/preview-price")
def preview_subscription_price(
    payload: SubscriptionCreate,
    db: Session = Depends(get_db)
):

    plan = db.query(Plan).filter(
        Plan.plan_id == payload.plan_id,
        Plan.is_active == True
    ).first()

    if not plan:
        raise HTTPException(404, "Plan not found.")

    if not plan.is_self_purchase:
        raise HTTPException(
            status_code=400,
            detail="For this plan please contact support/admin. Users cannot purchase directly."
        )

    validate_credit_selection(
        plan,
        payload.selected_resume_credits,
        payload.selected_job_post_credits,
        payload.selected_login_credits
    )

    resume_rate = resolve_pricing(db, plan.plan_id, "resume")
    job_rate = resolve_pricing(db, plan.plan_id, "job_posts")
    login_rate = resolve_pricing(db, plan.plan_id, "logins")

    resume_amount = payload.selected_resume_credits * resume_rate
    job_amount = payload.selected_job_post_credits * job_rate
    login_amount = payload.selected_login_credits * login_rate

    total_price = resume_amount + job_amount + login_amount

    return {
        "resume": {
            "credits": payload.selected_resume_credits,
            "rate": resume_rate,
            "amount": resume_amount
        },
        "job_posts": {
            "credits": payload.selected_job_post_credits,
            "rate": job_rate,
            "amount": job_amount
        },
        "logins": {
            "credits": payload.selected_login_credits,
            "rate": login_rate,
            "amount": login_amount
        },
        "total_price": total_price
    }



# CREATE SUBSCRIPTION
@router.post("/")
def create_subscription(
    payload: SubscriptionCreate,
    db: Session = Depends(get_db)
):

    plan = db.query(Plan).filter(
        Plan.plan_id == payload.plan_id,
        Plan.is_active == True
    ).first()

    if not plan:
        raise HTTPException(404, "Plan not found.")

    if not plan.is_self_purchase:
        raise HTTPException(
            status_code=400,
            detail="For this plan please contact support/admin. Users cannot purchase directly."
        )

    validate_subscriber_exists(db, payload.sub_id)

    validate_credit_selection(
        plan,
        payload.selected_resume_credits,
        payload.selected_job_post_credits,
        payload.selected_login_credits
    )

    resume_rate = resolve_pricing(db, plan.plan_id, "resume")
    job_rate = resolve_pricing(db, plan.plan_id, "job_posts")
    login_rate = resolve_pricing(db, plan.plan_id, "logins")

    resume_amount = payload.selected_resume_credits * resume_rate
    job_amount = payload.selected_job_post_credits * job_rate
    login_amount = payload.selected_login_credits * login_rate

    total_price = resume_amount + job_amount + login_amount

    price_snapshot = decimal_to_float({

        "resume": {
            "credits": payload.selected_resume_credits,
            "rate": resume_rate,
            "amount": resume_amount
        },

        "job_posts": {
            "credits": payload.selected_job_post_credits,
            "rate": job_rate,
            "amount": job_amount
        },

        "logins": {
            "credits": payload.selected_login_credits,
            "rate": login_rate,
            "amount": login_amount
        },

        "total": total_price
    })

    today = date.today()

    subscription = Subscription(

        subscription_id=_generate_next_subscription_id(db),

        sub_id=payload.sub_id,
        plan_id=payload.plan_id,

        selected_resume_credits=payload.selected_resume_credits,
        selected_job_post_credits=payload.selected_job_post_credits,
        selected_login_credits=payload.selected_login_credits,

        calculated_price=total_price,
        price_breakdown_json=price_snapshot,

        plan_start_date=today,
        plan_end_date=today + timedelta(days=plan.validity_days),

        subscription_status=SubscriptionStatus.PENDING
    )

    db.add(subscription)
    db.commit()
    db.refresh(subscription)

    # Create Razorpay Order
    order = create_razorpay_order(
        amount=float(total_price),
        receipt=subscription.subscription_id
    )

    return {
        "subscription": subscription,
        "razorpay_order_id": order["id"],
        "razorpay_amount": order["amount"],
        "razorpay_currency": order["currency"],
        "razorpay_key": RAZORPAY_KEY_ID
    }


# ADMIN SUBSCRIPTION CREATION
@router.post("/admin", response_model=SubscriptionOut)
def create_admin_subscription(
    payload: AdminSubscriptionCreate,
    db: Session = Depends(get_db)
):

    plan = db.query(Plan).filter(
        Plan.plan_id == payload.plan_id,
        Plan.is_active == True
    ).first()

    if not plan:
        raise HTTPException(404, "Plan not found.")

    if plan.is_self_purchase:
        raise HTTPException(
            status_code=400,
            detail="This plan must be purchased through the standard subscription Method."
        )
    
    validate_subscriber_exists(db, payload.sub_id)

    today = date.today()

    price_snapshot = decimal_to_float({
        "type": "admin_defined",
        "credits": {
            "resume": payload.selected_resume_credits,
            "job_posts": payload.selected_job_post_credits,
            "logins": payload.selected_login_credits
        },
        "total": payload.total_price
    })

    subscription = Subscription(

        subscription_id=_generate_next_subscription_id(db),

        sub_id=payload.sub_id,
        plan_id=payload.plan_id,

        selected_resume_credits=payload.selected_resume_credits,
        selected_job_post_credits=payload.selected_job_post_credits,
        selected_login_credits=payload.selected_login_credits,

        calculated_price=payload.total_price,
        price_breakdown_json=price_snapshot,

        plan_start_date=today,
        plan_end_date=today + timedelta(days=plan.validity_days),

        subscription_status=SubscriptionStatus.PENDING
    )

    db.add(subscription)
    db.commit()
    db.refresh(subscription)

    return subscription





# # #app/routers/subscriptions.py

# from fastapi import APIRouter, Depends, HTTPException, status
# from sqlalchemy.orm import Session
# from sqlalchemy import func, or_

# from datetime import date, timedelta 
# from database import get_db
# from decimal import Decimal

# from app.models.models import (
#     Subscription,
#     Plan,
#     CreditPricing
# )

# from app.schemas.schemas import (
#     AdminSubscriptionCreate,
#     SubscriptionCreate,
#     SubscriptionOut,
#     SubscriptionStatus
# )

# router = APIRouter( prefix="/subscriptions",  tags=["Subscriptions"])


# # ------------------- ID GENERATOR -----------------------
# def _generate_next_subscription_id(db: Session, padding: int = 6):

#     prefix = "SUB"
#     total_length = len(prefix) + padding

#     last = (
#         db.query(Subscription.subscription_id)
#         .filter(Subscription.subscription_id.like(f"{prefix}%"))
#         .filter(func.length(Subscription.subscription_id) == total_length)
#         .order_by(Subscription.subscription_id.desc())
#         .first()
#     )

#     if not last:
#         return f"{prefix}{1:0{padding}d}"

#     last_id = last[0]
#     numeric_part = last_id[len(prefix):]

#     if not numeric_part.isdigit():
#         return f"{prefix}{1:0{padding}d}"

#     return f"{prefix}{int(numeric_part)+1:0{padding}d}"

# #----------------------Helpers----------------------------

# def decimal_to_float(data):
#     """
#     Recursively convert Decimal values to float
#     so they can be stored in JSON fields.
#     """
#     if isinstance(data, Decimal):
#         return float(data)

#     if isinstance(data, dict):
#         return {k: decimal_to_float(v) for k, v in data.items()}

#     if isinstance(data, list):
#         return [decimal_to_float(v) for v in data]

#     return data

# # CREDIT VALIDATION
# def validate_credit_selection(plan, resume, job_posts, logins):

#     options = plan.credit_structure

#     resume_allowed = options["resume"]
#     job_allowed = options["job_posts"]
#     login_allowed = options["logins"]

#     errors = []

#     if resume not in resume_allowed:
#         errors.append(f"Resume credits must be one of {resume_allowed}")

#     if job_posts not in job_allowed:
#         errors.append(f"Job post credits must be one of {job_allowed}")

#     if logins not in login_allowed:
#         errors.append(f"Login credits must be one of {login_allowed}")

#     if errors:
#         raise HTTPException(
#             status_code=400,
#             detail={
#                 "message": "Invalid credit selection.",
#                 "allowed_values": {
#                     "resume": resume_allowed,
#                     "job_posts": job_allowed,
#                     "logins": login_allowed
#                 },
#                 "errors": errors
#             }
#         )


# # PRICING RESOLUTION
# def resolve_pricing(db: Session, plan_id, credit_type):

#     today = date.today()

#     # PLAN SPECIFIC PRICING
#     pricing = db.query(CreditPricing).filter(
#         CreditPricing.plan_id == plan_id,
#         CreditPricing.credit_type == credit_type,
#         CreditPricing.is_active == True,
#         CreditPricing.effective_from <= today,
#         or_(
#             CreditPricing.effective_to == None,
#             CreditPricing.effective_to >= today
#         )
#     ).first()

#     # GLOBAL PRICING FALLBACK
#     if not pricing:

#         pricing = db.query(CreditPricing).filter(
#             CreditPricing.plan_id == None,
#             CreditPricing.credit_type == credit_type,
#             CreditPricing.is_active == True,
#             CreditPricing.effective_from <= today,
#             or_(
#                 CreditPricing.effective_to == None,
#                 CreditPricing.effective_to >= today
#             )
#         ).first()

#     if not pricing:
#         raise HTTPException(
#             status_code=400,
#             detail=f"No active pricing found for {credit_type}."
#         )

#     return pricing.rate_per_credit

# #--------------------------------------------------------------------------------------------------------------

# # PRICE PREVIEW API
# @router.post("/preview-price")
# def preview_subscription_price(
#     payload: SubscriptionCreate,
#     #current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
#     db: Session = Depends(get_db)
# ):

#     plan = db.query(Plan).filter(
#         Plan.plan_id == payload.plan_id,
#         Plan.is_active == True
#     ).first()

#     if not plan:
#         raise HTTPException(404, "Plan not found.")
    
#     if not plan.is_self_purchase:
#         raise HTTPException(
#             status_code=400,
#             detail= "For this Plan  Please contact support/admin . users cannot be purchased directly."
#         )

#     # validate selection
#     if plan.is_self_purchase:
#         validate_credit_selection(
#             plan,
#             payload.selected_resume_credits,
#             payload.selected_job_post_credits,
#             payload.selected_login_credits
#         )

#     # resolve pricing
#     resume_rate = resolve_pricing(db, plan.plan_id, "resume")
#     job_rate = resolve_pricing(db, plan.plan_id, "job_posts")
#     login_rate = resolve_pricing(db, plan.plan_id, "logins")

#     resume_amount = payload.selected_resume_credits * resume_rate
#     job_amount = payload.selected_job_post_credits * job_rate
#     login_amount = payload.selected_login_credits * login_rate

#     total_price = resume_amount + job_amount + login_amount

#     return {
#         "resume": {
#             "credits": payload.selected_resume_credits,
#             "rate": resume_rate,
#             "amount": resume_amount
#         },
#         "job_posts": {
#             "credits": payload.selected_job_post_credits,
#             "rate": job_rate,
#             "amount": job_amount
#         },
#         "logins": {
#             "credits": payload.selected_login_credits,
#             "rate": login_rate,
#             "amount": login_amount
#         },
#         "total_price": total_price
#     }



# # CREATE SUBSCRIPTION (ONLY WHEN USER CLICKS PAYMENT)
# @router.post("/", response_model=SubscriptionOut)
# def create_subscription(
#     payload: SubscriptionCreate,
#     #current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
#     db: Session = Depends(get_db)
# ):

#     plan = db.query(Plan).filter(
#         Plan.plan_id == payload.plan_id,
#         Plan.is_active == True
#     ).first()

#     if not plan:
#         raise HTTPException(404, "Plan not found.")

#     # if plan.is_self_purchase:
#     #     validate_credit_selection(
#     #         plan,
#     #         payload.selected_resume_credits,
#     #         payload.selected_job_post_credits,
#     #         payload.selected_login_credits
#     #     )

#     if not plan.is_self_purchase:
#         raise HTTPException(
#             status_code=400,
#             detail="For this plan Please contact support/admin . users cannot be purchased directly."
#         )

#     validate_credit_selection(
#         plan,
#         payload.selected_resume_credits,
#         payload.selected_job_post_credits,
#         payload.selected_login_credits
#     )

#     # pricing
#     resume_rate = resolve_pricing(db, plan.plan_id, "resume")
#     job_rate = resolve_pricing(db, plan.plan_id, "job_posts")
#     login_rate = resolve_pricing(db, plan.plan_id, "logins")

#     resume_amount = payload.selected_resume_credits * resume_rate
#     job_amount = payload.selected_job_post_credits * job_rate
#     login_amount = payload.selected_login_credits * login_rate

#     total_price = resume_amount + job_amount + login_amount

#     price_snapshot = {

#         "resume": {
#             "credits": payload.selected_resume_credits,
#             "rate": resume_rate,
#             "amount": resume_amount
#         },

#         "job_posts": {
#             "credits": payload.selected_job_post_credits,
#             "rate": job_rate,
#             "amount": job_amount
#         },

#         "logins": {
#             "credits": payload.selected_login_credits,
#             "rate": login_rate,
#             "amount": login_amount
#         },

#         "total": total_price
#     }
#     price_snapshot = decimal_to_float(price_snapshot)
#     today = date.today()
#     subscription = Subscription(

#         subscription_id=_generate_next_subscription_id(db),
#         sub_id=payload.sub_id,
#         # sub_id = current_user,
#         plan_id=payload.plan_id,

#         selected_resume_credits=payload.selected_resume_credits,
#         selected_job_post_credits=payload.selected_job_post_credits,
#         selected_login_credits=payload.selected_login_credits,

#         calculated_price=total_price,
#         price_breakdown_json=price_snapshot,

#         plan_start_date=today,
#         plan_end_date=today + timedelta(days=plan.validity_days),

#         subscription_status=SubscriptionStatus.PENDING
#     )

#     db.add(subscription)
#     db.commit()
#     db.refresh(subscription)

#     return subscription


# # ADMIN SUBSCRIPTION CREATION (ADVANCED PLAN)
# @router.post("/admin", response_model=SubscriptionOut)
# def create_admin_subscription(
#     payload: AdminSubscriptionCreate,
#     #current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
#     db: Session = Depends(get_db)
# ):

#     plan = db.query(Plan).filter(
#         Plan.plan_id == payload.plan_id,
#         Plan.is_active == True
#     ).first()

#     if not plan:
#         raise HTTPException(
#             status_code=404,
#             detail="Plan not found."
#         )

#     # Ensure only selft purchased / advanced plans use this endpoint
#     if plan.is_self_purchase:
#         raise HTTPException(
#             status_code=400,
#             detail="This plan must be purchased through the standard subscription endpoint."
#         )

#     today = date.today()

#     price_snapshot = {
#         "type": "admin_defined",
#         "credits": {
#             "resume": payload.selected_resume_credits,
#             "job_posts": payload.selected_job_post_credits,
#             "logins": payload.selected_login_credits
#         },
#         "total": float(payload.total_price)
#     }

#     subscription = Subscription(

#         subscription_id=_generate_next_subscription_id(db),

#         sub_id=payload.sub_id,
#         plan_id=payload.plan_id,

#         selected_resume_credits=payload.selected_resume_credits,
#         selected_job_post_credits=payload.selected_job_post_credits,
#         selected_login_credits=payload.selected_login_credits,

#         calculated_price=payload.total_price,
#         price_breakdown_json=price_snapshot,

#         plan_start_date=today,
#         plan_end_date=today + timedelta(days=plan.validity_days),

#         subscription_status=SubscriptionStatus.PENDING
#     )

#     db.add(subscription)
#     db.commit()
#     db.refresh(subscription)

#     return subscription
