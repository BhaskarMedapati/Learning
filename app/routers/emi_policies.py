# app/routers/emi_policies.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import get_db

from app.models.models import (
    EMIPolicy,
    Subscription,
    Plan
)

from app.schemas.schemas import (
    EMIPolicyCreate,
    EMIPolicyOut,
    EMIPolicyUpdate
)

router = APIRouter(
    prefix="/emi-policies",
    tags=["EMI Policies"]
)

# -------------------- EMI POLICY ID GENERATOR --------------------
def _generate_next_policy_id(db: Session, padding: int = 6):

    prefix = "EMIPOLICY"
    total_length = len(prefix) + padding

    last = (
        db.query(EMIPolicy.emi_policy_id)
        .filter(EMIPolicy.emi_policy_id.like(f"{prefix}%"))
        .filter(func.length(EMIPolicy.emi_policy_id) == total_length)
        .order_by(EMIPolicy.emi_policy_id.desc())
        .first()
    )

    if not last:
        return f"{prefix}{1:0{padding}d}"

    last_id = last[0]
    numeric_part = last_id[len(prefix):]

    if not numeric_part.isdigit():
        return f"{prefix}{1:0{padding}d}"

    return f"{prefix}{int(numeric_part)+1:0{padding}d}"


#-------------- VALIDATE EMI POLICY STRUCTURE --------------------
def validate_policy_structure(subscription, installments):

    if not installments:
        raise HTTPException(
            status_code=400,
            detail="Installments definition cannot be empty."
        )

    total_percentage = 0

    total_resume = 0
    total_job_posts = 0
    total_logins = 0

    expected_emi = 1

    for inst in installments:

        # emi_number = inst["emi_number"]
        # percentage = inst["percentage"]
        # credits = inst["credits"]
        emi_number = inst.get("emi_number")
        percentage = inst.get("percentage")
        credits = inst.get("credits", {})

        #EMI ORDER VALIDATION
        if emi_number != expected_emi:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid EMI order. Expected installment {expected_emi} but received {emi_number}. Installments must be sequential (1,2,3...)."
            )

        expected_emi += 1
        #PERCENTAGE VALIDATION
        total_percentage += percentage

        #CREDIT CALCULATION
        total_resume += credits.get("resume", 0)
        total_job_posts += credits.get("job_posts", 0)
        total_logins += credits.get("logins", 0)

    # TOTAL PERCENTAGE VALIDATION
    if total_percentage != 100:
        raise HTTPException(
            status_code=400,
            detail=f"Total installment percentage must equal 100. Currently defined total is {total_percentage}."
        )

    # CREDIT LIMIT VALIDATION 
    if subscription:

        if total_resume > subscription.selected_resume_credits:
            raise HTTPException(
                status_code=400,
                detail=f"Requested resume credits {total_resume} exceed subscription total {subscription.selected_resume_credits}."
            )

        if total_job_posts > subscription.selected_job_post_credits:
            raise HTTPException(
                status_code=400,
                detail=f"Requested job post credits {total_job_posts} exceed subscription total {subscription.selected_job_post_credits}."
            )

        if total_logins > subscription.selected_login_credits:
            raise HTTPException(
                status_code=400,
                detail=f"Requested login credits {total_logins} exceed subscription total {subscription.selected_login_credits}."
            )

# --------------------VALIDATE POLICY UNIQUENESS --------------------
def validate_policy_uniqueness(db: Session, subscription_id, plan_id):

    # subscription policy
    if subscription_id:

        existing = db.query(EMIPolicy).filter(
            EMIPolicy.subscription_id == subscription_id,
            EMIPolicy.is_active == True
        ).first()

        if existing:
            raise HTTPException(
                status_code=400,
                detail="Active EMI policy already exists for this subscription."
            )

    # plan policy
    elif plan_id:

        existing = db.query(EMIPolicy).filter(
            EMIPolicy.plan_id == plan_id,
            EMIPolicy.subscription_id == None,
            EMIPolicy.is_active == True
        ).first()

        if existing:
            raise HTTPException(
                status_code=400,
                detail="Active EMI policy already exists for this plan."
            )

    # global policy
    else:

        existing = db.query(EMIPolicy).filter(
            EMIPolicy.plan_id == None,
            EMIPolicy.subscription_id == None,
            EMIPolicy.is_active == True
        ).first()

        if existing:
            raise HTTPException(
                status_code=400,
                detail="Global EMI policy already exists."
            )
#---------------------------------------------------------------------
def validate_policy_activation(db: Session, policy: EMIPolicy):

    if policy.subscription_id:

        existing = db.query(EMIPolicy).filter(
            EMIPolicy.subscription_id == policy.subscription_id,
            EMIPolicy.is_active == True,
            EMIPolicy.emi_policy_id != policy.emi_policy_id
        ).first()

        if existing:
            raise HTTPException(
                status_code=400,
                detail="Another active EMI policy already exists for this subscription."
            )

    elif policy.plan_id:

        existing = db.query(EMIPolicy).filter(
            EMIPolicy.plan_id == policy.plan_id,
            EMIPolicy.subscription_id == None,
            EMIPolicy.is_active == True,
            EMIPolicy.emi_policy_id != policy.emi_policy_id
        ).first()

        if existing:
            raise HTTPException(
                status_code=400,
                detail="Another active EMI policy already exists for this plan."
            )

    else:

        existing = db.query(EMIPolicy).filter(
            EMIPolicy.subscription_id == None,
            EMIPolicy.plan_id == None,
            EMIPolicy.is_active == True,
            EMIPolicy.emi_policy_id != policy.emi_policy_id
        ).first()

        if existing:
            raise HTTPException(
                status_code=400,
                detail="Another global EMI policy is already active."
            )

# -------------------------------------------------------
# VALIDATE POLICY UPDATE ALLOWED

def validate_policy_update_allowed(db: Session, policy: EMIPolicy):

    from app.models.models import EMIData, Subscription

    # 1️⃣ Subscription-specific policy
    if policy.subscription_id:

        active_emi = db.query(EMIData).filter(
            EMIData.subscription_id == policy.subscription_id,
            EMIData.emi_status.in_(["PENDING", "OVERDUE"])
        ).first()

        if active_emi:
            raise HTTPException(
                status_code=400,
                detail="EMI policy cannot be updated because an EMI schedule is already active for this subscription."
            )

    # 2️⃣ Plan-based policy
    elif policy.plan_id:

        active_emi = db.query(EMIData).join(
            Subscription,
            EMIData.subscription_id == Subscription.subscription_id
        ).filter(
            Subscription.plan_id == policy.plan_id,
            EMIData.emi_status.in_(["PENDING", "OVERDUE"])
        ).first()

        if active_emi:
            raise HTTPException(
                status_code=400,
                detail="EMI policy cannot be updated because it is currently used by active EMI schedules."
            )

    # 3️⃣ Global policy
    else:

        active_emi = db.query(EMIData).filter(
            EMIData.emi_status.in_(["PENDING", "OVERDUE"])
        ).first()

        if active_emi:
            raise HTTPException(
                status_code=400,
                detail="Global EMI policy cannot be updated because active EMI schedules exist."
            )
        


# --------------------CREATE EMI POLICY----------------------------------------
# @router.post("/", response_model=EMIPolicyOut)
# def create_emi_policy(
#     payload: EMIPolicyCreate,
#     db: Session = Depends(get_db)
# ):

#     validate_policy_uniqueness(
#         db,
#         payload.subscription_id,
#         payload.plan_id
#     )

#     installments = payload.installments_json.get("installments")

#     if not installments:
#         raise HTTPException(
#             status_code=400,
#             detail="installments definition missing."
#         )

#     subscription = None

#     if payload.subscription_id:

#         subscription = db.query(Subscription).filter(
#             Subscription.subscription_id == payload.subscription_id
#         ).first()

#         if not subscription:
#             raise HTTPException(
#                 status_code=404,
#                 detail="Subscription not found."
#             )

#     if payload.plan_id:

#         plan = db.query(Plan).filter(
#             Plan.plan_id == payload.plan_id
#         ).first()

#         if not plan:
#             raise HTTPException(
#                 status_code=404,
#                 detail="Plan not found."
#             )

#     validate_policy_structure(subscription, installments)

#     policy = EMIPolicy(

#         emi_policy_id=_generate_next_policy_id(db),

#         subscription_id=payload.subscription_id,
#         plan_id=payload.plan_id,

#         installments_json=payload.installments_json,
#         is_active=payload.is_active
#     )

#     db.add(policy)
#     db.commit()
#     db.refresh(policy)

#     return policy

# --------------------CREATE EMI POLICY----------------------------------------

@router.post("/", response_model=EMIPolicyOut)
def create_emi_policy(
    payload: EMIPolicyCreate,
    db: Session = Depends(get_db)
):
    # Prevent invalid scope
    if payload.subscription_id and payload.plan_id:
        raise HTTPException(
            status_code=400,
            detail="Policy cannot be created for both subscription and plan. Choose only one scope."
        )

    validate_policy_uniqueness(
        db,
        payload.subscription_id,
        payload.plan_id
    )

    installments = payload.installments_json.get("installments")

    if not installments:
        raise HTTPException(
            status_code=400,
            detail="installments definition missing."
        )

    subscription = None

    # Validate subscription
    if payload.subscription_id:

        subscription = db.query(Subscription).filter(
            Subscription.subscription_id == payload.subscription_id
        ).first()

        if not subscription:
            raise HTTPException(
                status_code=404,
                detail="Subscription not found."
            )

    # Validate plan
    if payload.plan_id:

        plan = db.query(Plan).filter(
            Plan.plan_id == payload.plan_id
        ).first()

        if not plan:
            raise HTTPException(
                status_code=404,
                detail="Plan not found."
            )

        # EMI allowed check
        if not plan.is_emi_allowed:
            raise HTTPException(
                status_code=400,
                detail=f"EMI is not allowed for plan {plan.plan_id}."
            )

    validate_policy_structure(subscription, installments)

    policy = EMIPolicy(

        emi_policy_id=_generate_next_policy_id(db),

        subscription_id=payload.subscription_id,
        plan_id=payload.plan_id,

        installments_json=payload.installments_json,
        is_active=payload.is_active
    )

    db.add(policy)
    db.commit()
    db.refresh(policy)

    return policy


# --------------------LIST EMI POLICIES --------------------
@router.get("/", response_model=list[EMIPolicyOut])
def list_emi_policies(
    subscription_id: str | None = None,
    plan_id: str | None = None,
    db: Session = Depends(get_db)
):

    query = db.query(EMIPolicy)

    if subscription_id:
        query = query.filter(EMIPolicy.subscription_id == subscription_id)

    if plan_id:
        query = query.filter(EMIPolicy.plan_id == plan_id)

    return query.order_by(EMIPolicy.created_at.desc()).all()

#-------------------------update_emi_policy----------------------------------
@router.put("/{policy_id}", response_model=EMIPolicyOut)
def update_emi_policy(
    policy_id: str,
    payload: EMIPolicyUpdate,
    db: Session = Depends(get_db)
):

    policy = db.query(EMIPolicy).filter(
        EMIPolicy.emi_policy_id == policy_id
    ).first()

    if not policy:
        raise HTTPException(
            status_code=404,
            detail="EMI policy not found."
        )

    validate_policy_update_allowed(db, policy)

    update_data = payload.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="At least one field must be provided for update."
        )

    # Validate installments if updated
    if "installments_json" in update_data:

        installments = update_data["installments_json"].get("installments")

        if not installments:
            raise HTTPException(
                status_code=400,
                detail="installments definition missing."
            )

        subscription = None

        if policy.subscription_id:
            subscription = db.query(Subscription).filter(
                Subscription.subscription_id == policy.subscription_id
            ).first()

        validate_policy_structure(subscription, installments)

    # Apply updates
    for field, value in update_data.items():
        setattr(policy, field, value)

    # Validate activation rule
    if "is_active" in update_data and update_data["is_active"]:

        validate_policy_activation(db, policy)

    db.commit()
    db.refresh(policy)

    return policy

# # --------------------DELETE EMI POLICY --------------------


# @router.delete("/{policy_id}")
# def delete_emi_policy(
#     policy_id: str,
#     db: Session = Depends(get_db)
# ):

#     policy = db.query(EMIPolicy).filter(
#         EMIPolicy.emi_policy_id == policy_id
#     ).first()

#     if not policy:
#         raise HTTPException(
#             status_code=404,
#             detail="EMI policy not found."
#         )

#     db.delete(policy)
#     db.commit()

#     return {"message": "EMI policy deleted successfully."}