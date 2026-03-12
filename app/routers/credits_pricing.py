# #app/routers/credits_pricing.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Annotated, Optional
from datetime import date
from decimal import Decimal

from app.models.models import CreditPricing, Plan
from app.schemas.schemas import (
    CreditPricingCreate,
    CreditPricingUpdate,
    CreditPricingOut,
)
from database import get_db
# from app.utils.auth import get_current_user

router = APIRouter(prefix="/credit-pricing", tags=["Credit Pricing"])


#----------------------- VALIDATIONS ---------------------

def raise_app_error(message: str, status_code: int = 400):
    raise HTTPException(
        status_code=status_code,
        detail=message
    )

def _validate_plan_exists(db: Session, plan_id: Optional[str]):
    if plan_id:
        plan = db.query(Plan).filter(Plan.plan_id == plan_id).first()
        if not plan:
            raise_app_error("Plan not found.", 404)


def _validate_rate(rate: Optional[Decimal]):
    if rate is not None and rate <= 0:
        raise_app_error("rate_per_credit must be greater than 0.")


def _validate_dates(effective_from: date, effective_to: Optional[date]):
    if effective_to and effective_to < effective_from:
        raise_app_error(
            "effective_to must be greater than or equal to effective_from."
        )


def _validate_pricing_overlap(
    db: Session,
    plan_id,
    credit_type,
    effective_from,
    effective_to,
    exclude_id: Optional[str] = None
):
    query = db.query(CreditPricing).filter(
        CreditPricing.credit_type == credit_type
    )

    if plan_id is None:
        query = query.filter(CreditPricing.plan_id.is_(None))
    else:
        query = query.filter(CreditPricing.plan_id == plan_id)

    if exclude_id:
        query = query.filter(CreditPricing.pricing_id != exclude_id)

    existing_records = query.all()
    new_to = effective_to or date.max

    for record in existing_records:
        existing_from = record.effective_from
        existing_to = record.effective_to or date.max

        if not (new_to < existing_from or effective_from > existing_to):
            raise_app_error(
                f"Pricing date range overlaps with existing record (ID: {record.pricing_id})."
            )


#-----------------------------ID GENERATOR----------------------------------
def _generate_next_pricing_id(db: Session, padding: int = 6) -> str:
    prefix = "PRICE"
    total_length = len(prefix) + padding

    last = (
        db.query(CreditPricing.pricing_id)
        .filter(CreditPricing.pricing_id.like(f"{prefix}%"))
        .filter(func.length(CreditPricing.pricing_id) == total_length)
        .order_by(CreditPricing.pricing_id.desc())
        .first()
    )

    if not last:
        return f"{prefix}{1:0{padding}d}"

    last_id = last[0]
    numeric_part = last_id[len(prefix):]

    if not numeric_part.isdigit():
        return f"{prefix}{1:0{padding}d}"

    return f"{prefix}{int(numeric_part)+1:0{padding}d}"


#-------------------------------------------------------------------------------------------------------------------
@router.post("/", response_model=CreditPricingOut, status_code=201)
def create_pricing(
    payload: CreditPricingCreate,
    db: Session = Depends(get_db)
    # current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
):

    _validate_plan_exists(db, payload.plan_id)
    _validate_rate(payload.rate_per_credit)
    _validate_dates(payload.effective_from, payload.effective_to)

    _validate_pricing_overlap(
        db,
        payload.plan_id,
        payload.credit_type,
        payload.effective_from,
        payload.effective_to
    )

    try:
        pricing_id = _generate_next_pricing_id(db)

        new_pricing = CreditPricing(
            pricing_id=pricing_id,
            plan_id=payload.plan_id,
            credit_type=payload.credit_type,
            rate_per_credit=payload.rate_per_credit,
            effective_from=payload.effective_from,
            effective_to=payload.effective_to,
            description=payload.description,
            is_active=payload.is_active,
            # created_by=current_user
        )

        db.add(new_pricing)
        db.commit()
        db.refresh(new_pricing)

        return new_pricing

    except Exception:
        db.rollback()
        raise_app_error(
            "Unable to create pricing record. Please try again.",
            500
        )


@router.put("/{pricing_id}", response_model=CreditPricingOut)
def update_pricing(
    pricing_id: str,
    payload: CreditPricingUpdate,
    db: Session = Depends(get_db),
    # current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
):

    pricing = db.query(CreditPricing).filter(
        CreditPricing.pricing_id == pricing_id
    ).first()

    if not pricing:
        raise_app_error("Pricing record not found.", 404)

    update_data = payload.model_dump(exclude_unset=True)

    if "rate_per_credit" in update_data:
        _validate_rate(update_data["rate_per_credit"])

    new_from = update_data.get("effective_from", pricing.effective_from)
    new_to = update_data.get("effective_to", pricing.effective_to)

    if "effective_from" in update_data or "effective_to" in update_data:
        _validate_dates(new_from, new_to)

        _validate_pricing_overlap(
            db,
            pricing.plan_id,
            pricing.credit_type,
            new_from,
            new_to,
            exclude_id=pricing_id
        )

    try:
        for field, value in update_data.items():
            setattr(pricing, field, value)

        # pricing.updated_by = current_user

        db.commit()
        db.refresh(pricing)

        return pricing

    except Exception:
        db.rollback()
        raise_app_error(
            "Unable to update pricing record. Please try again.",
            500
        )


@router.get("/", response_model=list[CreditPricingOut])
def list_pricing(
    plan_id: Optional[str] = None,
    pricing_id: Optional[str]=None,
    credit_type: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):

    query = db.query(CreditPricing)

    if plan_id:
        query = query.filter(CreditPricing.plan_id == plan_id)
        
    if pricing_id :
        query = query.filter(CreditPricing.pricing_id==pricing_id)

    if credit_type:
        query = query.filter(CreditPricing.credit_type == credit_type)

    if is_active is not None:
        query = query.filter(CreditPricing.is_active == is_active)

    return query.order_by(CreditPricing.created_at.desc()).all()



@router.delete("/{pricing_id}", status_code=200)
def delete_pricing(pricing_id: str, db: Session = Depends(get_db)):

    pricing = db.query(CreditPricing).filter(
        CreditPricing.pricing_id == pricing_id
    ).first()

    if not pricing:
        raise_app_error("Pricing record not found.", 404)

    try:
        db.delete(pricing)
        db.commit()

        return {"message": "Pricing deleted successfully."}

    except Exception:
        db.rollback()
        raise_app_error(
            "Unable to delete pricing record. Please try again.",
            500
        )




# from fastapi import APIRouter, Depends, HTTPException, status
# from sqlalchemy.orm import Session
# from sqlalchemy import func
# from typing import Annotated, Optional
# from datetime import date

# from app.models.models import CreditPricing, Plan
# from app.schemas.schemas import (
#     CreditPricingCreate,
#     CreditPricingUpdate,
#     CreditPricingOut,
# )

# #from app.utils.auth import get_current_user

# from database import get_db

# router = APIRouter(prefix="/credit-pricing", tags=["Credit Pricing"])

# def _generate_next_pricing_id(db: Session, padding: int = 6) -> str:
#     prefix = "PRICE"
#     total_length = len(prefix) + padding

#     last = (
#         db.query(CreditPricing.pricing_id)
#         .filter(CreditPricing.pricing_id.like(f"{prefix}%"))
#         .filter(func.length(CreditPricing.pricing_id) == total_length)
#         .order_by(CreditPricing.pricing_id.desc())
#         .first()
#     )

#     if not last:
#         return f"{prefix}{1:0{padding}d}"

#     last_id = last[0]
#     numeric_part = last_id[len(prefix):]

#     if not numeric_part.isdigit():
#         return f"{prefix}{1:0{padding}d}"

#     return f"{prefix}{int(numeric_part)+1:0{padding}d}"


# def _validate_pricing_overlap(
#     db: Session,
#     plan_id,
#     credit_type,
#     effective_from,
#     effective_to,
#     exclude_id: Optional[str] = None
# ):
#     query = db.query(CreditPricing).filter(
#         CreditPricing.credit_type == credit_type
#     )

#     if plan_id is None:
#         query = query.filter(CreditPricing.plan_id.is_(None))
#     else:
#         query = query.filter(CreditPricing.plan_id == plan_id)

#     if exclude_id:
#         query = query.filter(CreditPricing.pricing_id != exclude_id)

#     existing_records = query.all()

#     new_to = effective_to or date.max

#     for record in existing_records:
#         existing_from = record.effective_from
#         existing_to = record.effective_to or date.max

#         if not (new_to < existing_from or effective_from > existing_to):
#             raise HTTPException(
#                 status_code=400,
#                 detail="Pricing date range overlaps with an existing pricing record."
#             )


# @router.post("/", response_model=CreditPricingOut, status_code=201)
# def create_pricing(
#     payload: CreditPricingCreate,
#       db: Session = Depends(get_db)
#      # current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
#       ):

#     # plan = db.query(Plan).filter(Plan.plan_id == payload.plan_id).first()
#     # if not plan:
#     #     raise HTTPException(404, "Plan not found.")
#     if payload.plan_id:
#         plan = db.query(Plan).filter(Plan.plan_id == payload.plan_id).first()
#         if not plan:
#             raise HTTPException(404, "Plan not found.")

#     # Overlap validation
#     _validate_pricing_overlap(
#         db,
#         payload.plan_id,
#         payload.credit_type,
#         payload.effective_from,
#         payload.effective_to
#     )

#     pricing_id = _generate_next_pricing_id(db)

#     new_pricing = CreditPricing(
#         pricing_id=pricing_id,
#         plan_id=payload.plan_id,
#         credit_type=payload.credit_type,
#         rate_per_credit=payload.rate_per_credit,
#         effective_from=payload.effective_from,
#         effective_to=payload.effective_to,
#         description=payload.description,
#         is_active=payload.is_active,
#         # created_by=current_user   
#     )

#     db.add(new_pricing)
#     db.commit()
#     db.refresh(new_pricing)

#     return new_pricing        


# @router.put("/{pricing_id}", response_model=CreditPricingOut)
# def update_pricing(
#     pricing_id: str,
#     payload: CreditPricingUpdate,
#     db: Session = Depends(get_db),
#     #current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
# ):

#     pricing = db.query(CreditPricing).filter(
#         CreditPricing.pricing_id == pricing_id
#     ).first()

#     if not pricing:
#         raise HTTPException(404, "Pricing record not found.")

#     update_data = payload.model_dump(exclude_unset=True)

#     new_from = update_data.get("effective_from", pricing.effective_from)
#     new_to = update_data.get("effective_to", pricing.effective_to)

#     if "effective_from" in update_data or "effective_to" in update_data:
#         _validate_pricing_overlap(
#             db,
#             pricing.plan_id,
#             pricing.credit_type,
#             new_from,
#             new_to,
#             exclude_id=pricing_id
#         )

#     for field, value in update_data.items():
#         setattr(pricing, field, value)
#     #pricing.updated_by = current_user   # ✅ ADD
#     db.commit()
#     db.refresh(pricing)

#     return pricing

# @router.get("/", response_model=list[CreditPricingOut])
# def list_pricing(
#     plan_id: Optional[str] = None,
#     credit_type: Optional[str] = None,
#     is_active: Optional[bool] = None,
#     db: Session = Depends(get_db)
# ):

#     query = db.query(CreditPricing)

#     if plan_id:
#         query = query.filter(CreditPricing.plan_id == plan_id)

#     if credit_type:
#         query = query.filter(CreditPricing.credit_type == credit_type)

#     if is_active is not None:
#         query = query.filter(CreditPricing.is_active == is_active)

#     return query.order_by(CreditPricing.created_at.desc()).all()


# @router.patch("/{pricing_id}/deactivate")
# def deactivate_pricing(pricing_id: str, db: Session = Depends(get_db)):

#     pricing = db.query(CreditPricing).filter(
#         CreditPricing.pricing_id == pricing_id
#     ).first()

#     if not pricing:
#         raise HTTPException(404, "Pricing record not found.")

#     if not pricing.is_active:
#         raise HTTPException(400, "Pricing is already inactive.")

#     pricing.is_active = False
#     db.commit()

#     return {"message": "Pricing deactivated successfully."}