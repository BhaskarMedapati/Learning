#app/routers/plans.py

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Optional, Annotated
from sqlalchemy import desc

from app.models.models import Plan
from database import get_db
from app.schemas.schemas import PlanCreate, PlanUpdate, PlanOut
#from app.utils.id_generator import generate_next_prefixed_id


# from utils.auth import validate_current_role   
from sqlalchemy import func

router = APIRouter( prefix="/plans",tags=["Plans"])


#--------------ID GENERATION ------------------
def _generate_next_plan_id(db: Session, padding: int = 6) -> str:
    prefix = "PLN"
    total_length = len(prefix) + padding

    last = (
        db.query(Plan.plan_id)
        .filter(Plan.plan_id.like(f"{prefix}%"))
        
        .filter(func.length(Plan.plan_id) == total_length)
        .order_by(Plan.plan_id.desc())
        .first()
    )

    if not last:
        return f"{prefix}{1:0{padding}d}"

    last_id = last[0]
    numeric_part = last_id[len(prefix):]

    if not numeric_part.isdigit():
        return f"{prefix}{1:0{padding}d}"

    next_number = int(numeric_part) + 1

    return f"{prefix}{next_number:0{padding}d}"


# ---------------- VALIDATION HELPERS ----------------

def _validate_plan_name(db: Session, plan_name: str, exclude_id: str = None):
    if not plan_name or not plan_name.strip():
        raise HTTPException(
            status_code=400,
            detail="Plan name is required."
        )

    query = db.query(Plan).filter(
        Plan.plan_name.ilike(plan_name.strip())
    )

    if exclude_id:
        query = query.filter(Plan.plan_id != exclude_id)

    if query.first():
        raise HTTPException(
            status_code=400,
            detail="Plan name already exists."
        )


def _validate_validity_days(validity_days: int):
    if validity_days is None:
        raise HTTPException(
            status_code=400,
            detail="validity_days is required."
        )

    if validity_days <= 0:
        raise HTTPException(
            status_code=400,
            detail="validity_days must be greater than 0."
        )



def _validate_plan_update(db: Session, plan_id: str, payload: PlanUpdate):
    plan = db.query(Plan).filter(Plan.plan_id == plan_id).first()

    if not plan:
        raise HTTPException(404, "Plan not found.")

    update_data = payload.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(400, "At least one field must be provided for update.")
    
    if "credit_structure" in update_data and update_data["credit_structure"] is None:
        raise HTTPException(400, "credit_structure cannot be null.")

    if "plan_name" in update_data:
        _validate_plan_name(db, update_data["plan_name"], exclude_id=plan_id)

    if "validity_days" in update_data:
        _validate_validity_days(update_data["validity_days"])

    return plan, update_data


# ---------------- VALIDATION HELPERS ----------------

# def _validate_credit_structure(credit_structure: dict):
#     if not credit_structure:
#         raise HTTPException(
#             status_code=400,
#             detail="credit_structure is required."
#         )

#     required_keys = {"resume", "job_posts", "logins"}

#     if set(credit_structure.keys()) != required_keys:
#         raise HTTPException(
#             status_code=400,
#             detail="credit_structure must contain resume, job_posts, and logins."
#         )

#     for key, values in credit_structure.items():
#         if not isinstance(values, list) or not values:
#             raise HTTPException(
#                 status_code=400,
#                 detail=f"{key} must be a non-empty list."
#             )

#         if any(v < 0 for v in values):
#             raise HTTPException(
#                 status_code=400,
#                 detail=f"{key} cannot contain negative numbers."
#             )

#         if len(values) != len(set(values)):
#             raise HTTPException(
#                 status_code=400,
#                 detail=f"{key} contains duplicate values."
# )
        
# def validate_subscription_selection(plan: Plan, resume: int, job_posts: int, logins: int):
#     """
#     Validates user selection during subscription.
#     Ensures selected credits are allowed under the plan.
#     """

#     options = plan.credit_structure

#     if resume not in options["resume"]:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail=f"Invalid resume credit selection. Allowed: {options['resume']}"
#         )

#     if job_posts not in options["job_posts"]:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail=f"Invalid job_posts credit selection. Allowed: {options['job_posts']}"
#         )

#     if logins not in options["logins"]:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail=f"Invalid login credit selection. Allowed: {options['logins']}"
#         )



#-------------------- Create plans ------------------------
@router.post("/", response_model=PlanOut, status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: PlanCreate,
    db: Session = Depends(get_db),
    # current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
):
    # Validate
    _validate_plan_name(db, payload.plan_name)
    _validate_validity_days(payload.validity_days)

    plan_id = _generate_next_plan_id(db)

    new_plan = Plan(
        plan_id=plan_id,
        plan_name=payload.plan_name.strip(),
        validity_days=payload.validity_days,
        credit_structure=payload.credit_structure.model_dump(),
        is_emi_allowed=payload.is_emi_allowed,
        is_self_purchase=payload.is_self_purchase,
        is_active=payload.is_active
    )

    try:
        db.add(new_plan)
        db.commit()
        db.refresh(new_plan)
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create plan: {str(e)}"
        )

    return new_plan

#---------------Update ----------------------
@router.put("/{plan_id}", response_model=PlanOut)
def update_plan(
    plan_id: str,
    payload: PlanUpdate,
    db: Session = Depends(get_db),
    # current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
):
    plan, update_data = _validate_plan_update(db, plan_id, payload)

    if "plan_name" in update_data:
        update_data["plan_name"] = update_data["plan_name"].strip()

    if "credit_structure" in update_data and update_data["credit_structure"] is not None:

        credit_structure = update_data["credit_structure"]

        # If it's a Pydantic model, convert to dict
        if hasattr(credit_structure, "model_dump"):
            credit_structure = credit_structure.model_dump()

        update_data["credit_structure"] = credit_structure


    for field, value in update_data.items():
        setattr(plan, field, value)

    try:
        db.commit()
        db.refresh(plan)
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update plan: {str(e)}"
        )

    return plan


# ---------------- LIST PLANS (ADMIN) ----------------
@router.get("/", response_model=list[PlanOut])
def list_plans(
    plan_id: Optional[str] = Query(None),
    plan_name: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    is_emi_allowed: Optional[bool] = Query(None),
    is_self_purchase: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    # current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
):
    query = db.query(Plan)

    if plan_id:
        query = query.filter(Plan.plan_id == plan_id)

    if plan_name:
        query = query.filter(Plan.plan_name.ilike(f"%{plan_name}%"))

    if is_active is not None:
        query = query.filter(Plan.is_active == is_active)

    if is_emi_allowed is not None:
        query = query.filter(Plan.is_emi_allowed == is_emi_allowed)

    if is_self_purchase is not None:
        query = query.filter(Plan.is_self_purchase == is_self_purchase)

    return query.order_by(desc(Plan.created_at)).all()


# ---------------- ACTIVE PLANS (PUBLIC) ----------------

@router.get("/active", response_model=list[PlanOut])
def get_active_plans(
    db: Session = Depends(get_db)
):
    return db.query(Plan).filter(Plan.is_active == True).all()


# ---------------- DELETE ----------------

@router.delete("/{plan_id}", status_code=200)
def delete_plan(
    plan_id: str,
    db: Session = Depends(get_db),
    # current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
):
    plan = db.query(Plan).filter(Plan.plan_id == plan_id).first()

    if not plan:
        raise HTTPException(
            status_code=404,
            detail="Plan not found."
        )

    try:
        db.delete(plan)
        db.commit()
        # plan.is_active = False
        # db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete plan: {str(e)}"
        )

    return {"message": "Plan deleted successfully."}
    #return {"message": "Plan deactivated successfully."}





# # ---------------- CREATE PLAN ----------------
# @router.post("/", response_model=PlanOut, status_code=status.HTTP_201_CREATED)
# def create_plan(
#     payload: PlanCreate,
#     db: Session = Depends(get_db),
#     # current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
# ):
#     # Duplicate name check
#     existing = db.query(Plan).filter(
#         Plan.plan_name.ilike(payload.plan_name.strip())
#     ).first()

#     if existing:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail="Plan name already exists."
#         )

#     # Generate ID
#     plan_id = _generate_next_plan_id(db)

#     credit_structure_dict = payload.credit_structure.model_dump()

#     new_plan = Plan(
#         plan_id=plan_id,
#         plan_name=payload.plan_name.strip(),
#         validity_days=payload.validity_days,
#         credit_structure=credit_structure_dict,  
#         is_emi_allowed=payload.is_emi_allowed,
#         is_self_purchase=payload.is_self_purchase,
#         is_active=payload.is_active
#     )

#     db.add(new_plan)
#     db.commit()
#     db.refresh(new_plan)

#     return new_plan


# @router.put("/{plan_id}", response_model=PlanOut)
# def update_plan(
#     plan_id: str,
#     payload: PlanUpdate,
#     db: Session = Depends(get_db),
#     # current_user: Annotated[str, Depends(validate_current_role(["admin"]))]
# ):
#     plan = db.query(Plan).filter(Plan.plan_id == plan_id).first()

#     if not plan:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail="Plan not found."
#         )

#     update_data = payload.model_dump(exclude_unset=True)

#     # Business validation
#     if "plan_name" in update_data:
#         duplicate = db.query(Plan).filter(
#             Plan.plan_name.ilike(update_data["plan_name"].strip()),
#             Plan.plan_id != plan_id
#         ).first()

#         if duplicate:
#             raise HTTPException(
#                 status_code=status.HTTP_400_BAD_REQUEST,
#                 detail="Plan name already exists."
#             )

#         update_data["plan_name"] = update_data["plan_name"].strip()

#     for field, value in update_data.items():
#         setattr(plan, field, value)

#     db.commit()
#     db.refresh(plan)

#     return plan


# @router.delete("/{plan_id}", status_code=status.HTTP_200_OK)
# def delete_plan(
#     plan_id: str,
#     db: Session = Depends(get_db),
# ):
#     plan = db.query(Plan).filter(Plan.plan_id == plan_id).first()

#     if not plan:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail="Plan not found."
#         )

#     db.delete(plan)
#     db.commit()

#     return {"message": "Plan deleted successfully."}