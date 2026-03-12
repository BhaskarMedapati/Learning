#app/schemas/schemas.py

from pydantic import BaseModel, Field, ValidationInfo , field_validator, model_validator
from typing import Optional, Dict, Any , List
from datetime import date, datetime
from decimal import Decimal
from enum import Enum

class AccountStatusEnum(str, Enum):
    REGISTERED = "REGISTERED"
    SUBSCRIPTION_PAID = "SUBSCRIPTION_PAID" #purchased plan
    DOCUMENT_PENDING = "DOCUMENT_PENDING"
    SUBSCRIPTION_ACTIVE = "SUBSCRIPTION_ACTIVE" #subscription verified
    ACCOUNT_ACTIVE = "ACCOUNT_ACTIVE" #after account creation
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"
    EXPIRED = "EXPIRED"
    DELETION_REQUESTED = "DELETION_REQUESTED"
    DELETED = "DELETED"  # Soft deleted


class AccountStatusActionEnum(str, Enum):
    ACTIVATE = "activate"
    DEACTIVATE = "deactivate"

class EntityTypeEnum(str, Enum):
    TENANT = "TENANT"
    FRANCHISE = "FRANCHISE"

class TenantTypeEnum(str, Enum):
    COMPANY = "COMPANY"
    FREELANCER = "FREELANCER"

class FranchiseTypeEnum(str, Enum):
    COMPANY = "COMPANY"
    FREELANCER = "FREELANCER"

class DocumentStatusEnum(str, Enum):
    DRAFT = "DRAFT"
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REFER_BACK = "REFER_BACK"
    REJECTED = "REJECTED"

class DocumentReviewAction(str, Enum):
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    REFER_BACK = "REFER_BACK"    

#---------------------------------------------------------
class CreditType(str, Enum):
    resume = "resume"
    job_posts = "job_posts"
    logins = "logins"

class SubscriptionStatus(str, Enum):
    PENDING = "PENDING"
    SUBSCRIPTION_PAID = "SUBSCRIPTION_PAID" # AFTER PAYMENT SUCCESS
    ACCOUNT_ACTIVE = "ACCOUNT_ACTIVE"   #after account creation 
    # ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    SUSPENDED = "SUSPENDED"

class PaymentType(str, Enum):
    PREPAID = "PREPAID"
    EMI = "EMI"

class PaymentStatus(str, Enum):
    # INITIATED = "INITIATED"
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"

class EMIStatus(str, Enum):
    PENDING = "PENDING"
    PAID = "PAID"
    OVERDUE = "OVERDUE"

class RecruiterStatusEnum(str, Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    DELETED = "DELETED"

# ---------- PLAN SCHEMAS ---------------------

class CreditStructure(BaseModel):
    resume: List[int]
    job_posts: List[int]
    logins: List[int]

    @model_validator(mode="before")
    @classmethod
    def validate_required_keys(cls, values):
        if not isinstance(values, dict):
            raise ValueError("Invalid credit_structure format.")

        required_keys = {"resume", "job_posts", "logins"}

        if set(values.keys()) != required_keys:
            raise ValueError(
                "credit_structure must contain resume, job_posts, and logins."
            )

        return values

    @field_validator("resume", "job_posts", "logins")
    @classmethod
    def validate_credit_values(cls, values, info: ValidationInfo):
        field_name = info.field_name

        if not values:
            raise ValueError(f"{field_name} must not be empty.")

        if any(v < 0 for v in values):
            raise ValueError(f"{field_name} cannot contain negative numbers.")

        if len(values) != len(set(values)):
            raise ValueError(f"{field_name} contains duplicate values.")

        return sorted(values)


class PlanBase(BaseModel):
    plan_name: str
    validity_days: int
    credit_structure: CreditStructure

    is_emi_allowed: bool = True
    is_self_purchase: bool = True
    is_active: bool = True

class PlanCreate(PlanBase):
    pass

class PlanUpdate(BaseModel):
    plan_name: Optional[str] = None
    validity_days: Optional[int] = None
    credit_structure: Optional[CreditStructure] = None
    is_emi_allowed: Optional[bool] = None
    is_self_purchase: Optional[bool] = None
    is_active: Optional[bool] = None

class PlanOut(PlanBase):
    plan_id: str
    created_at: datetime
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


# class PlanBase(BaseModel):
#     plan_name: str
#     validity_days: int 

#     credit_structure: Dict[str, Any] = Field(
#         ...,example={
#             "resume": [11, 33, 66, 99],
#             "job_posts": [55, 110, 220, 330],
#             "logins": [1, 3, 5, 9]
#         },
#         description="Allowed selectable credit quantities for each credit type."
#     )

#     is_emi_allowed: bool = True
#     is_self_purchase: bool = True
#     is_active: bool = True



#------------CREDIT PRICING -----------------------

class CreditPricingBase(BaseModel):
    plan_id: Optional[str] = None
    credit_type: CreditType
    # credit_type: str = Field( ...,
    #     example="resume or logins or job_posts",
    #     description="Must be one of: resume, job_posts, logins"
    # )

    rate_per_credit: Decimal
    effective_from: date
    effective_to: Optional[date] = None
    is_active: bool = True
    description: Optional[str]

    @model_validator(mode="after")
    def validate_dates(self):
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("effective_to must be greater than or equal to effective_from.")
        return self

    @field_validator("rate_per_credit")
    @classmethod
    def validate_rate(cls, v):
        if v <= 0:
            raise ValueError("rate_per_credit must be greater than 0.")
        return v


class CreditPricingCreate(CreditPricingBase):
    pass

class CreditPricingUpdate(BaseModel):
    rate_per_credit: Optional[Decimal] = None
    effective_from: Optional[date] = None
    effective_to: Optional[date] = None
    is_active: Optional[bool] = None
    description: Optional[str] = None

    @field_validator("rate_per_credit")
    @classmethod
    def validate_rate(cls, v):
        # For partial update → only validate if provided
        if v is not None and v <= 0:
            raise ValueError("rate_per_credit must be greater than 0.")
        return v

    @model_validator(mode="after")
    def validate_dates(self):
        # Only validate if both are provided
        if self.effective_from and self.effective_to:
            if self.effective_to < self.effective_from:
                raise ValueError("effective_to must be greater than or equal to effective_from.")
        return self

class CreditPricingOut(CreditPricingBase):
    pricing_id: str
    # created_by: str
    # updated_by: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


#---------------SUBSCRIPTION ------------
class SubscriptionBase(BaseModel):
    sub_id: Optional[str] # remove field while authentication integrated
    plan_id: str
    selected_resume_credits: int
    selected_job_post_credits: int
    selected_login_credits: int

class SubscriptionCreate(SubscriptionBase):
    pass

class AdminSubscriptionCreate(SubscriptionBase):
    # sub_id: str # uncomment while authentication integrated
    total_price: Decimal

class SubscriptionOut(BaseModel):
    subscription_id: str
    sub_id: str
    plan_id: str
    selected_resume_credits: int
    selected_job_post_credits: int
    selected_login_credits: int
    calculated_price: Decimal

    price_breakdown_json: Dict[str, Any] = Field(
        ...,
        example={
            "resume": {"credits": 33, "rate": 1, "amount": 33},
            "job_posts": {"credits": 110, "rate": 1, "amount": 110},
            "logins": {"credits": 5, "rate": 1, "amount": 5},
            "total": 148
        },
        description="Snapshot of calculated pricing at time of purchase"
    )

    plan_start_date: date
    plan_end_date: date
    subscription_status: str
    created_at: datetime
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


#--------------PAYMENT-------------------

class PaymentBase(BaseModel):
    subscription_id: str
    # sub_id: str

    paid_amount: Decimal
    currency: str = Field(..., example="INR or USD or KWD ..etc")
    payment_type: PaymentType = Field(..., example="PREPAID")
    # payment_type: str = Field(..., example="PREPAID")
    payment_mode: Optional[str] = Field(None, example="UPI")

    emi_number: Optional[int] = None

class PaymentCreate(PaymentBase):
    pass

class PaymentOut(PaymentBase):
    payment_id: str
    payment_status: str
    transaction_id: Optional[str]
    gateway_response: Optional[Dict[str, Any]]

    payment_date: Optional[datetime]
    created_at: datetime
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


#---------------EMI POLICY ------------------
class EMIPolicyBase(BaseModel):
    subscription_id: Optional[str] = None
    plan_id: Optional[str] = None
    installments_json: Dict[str, Any] = Field(
        ...,
        example={
            "installments": [
                {
                    "emi_number": 1,
                    "percentage": 20,
                    "credits": {
                        "resume": 40,
                        "job_posts": 40,
                        "logins": 4
                    }
                },
                {
                    "emi_number": 2,
                    "percentage": 60,
                    "credits": {
                        "resume": 50,
                        "job_posts": 50,
                        "logins": 5
                    }
                },
                {
                    "emi_number": 3,
                    "percentage": 20,
                    "credits": {
                        "resume": 10,
                        "job_posts": 10,
                        "logins": 1
                    }
                }
            ]
        },
        description="EMI installment structure including payment percentage and credit release per installment"
    )

    emi_gap_days: int = 30
    is_active: bool = True


class EMIPolicyCreate(EMIPolicyBase):
    pass

class EMIPolicyUpdate(BaseModel):
    installments_json: Optional[Dict[str, Any]] = None
    emi_gap_days: Optional[int] = None
    is_active: Optional[bool] = None

class EMIPolicyOut(EMIPolicyBase):
    emi_policy_id: str
    created_at: datetime
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


# ----------EMI DATA-------------------
class EMIDataOut(BaseModel):
    emi_id: str
    subscription_id: str
    sub_id: str

    emi_number: int
    emi_amount: Decimal
    due_date: date

    payment_id: Optional[str]
    paid_amount: Optional[Decimal]
    paid_date: Optional[datetime]

    emi_status: str

    next_emi_date: Optional[date]
    next_emi_amount: Optional[Decimal]

    poc_details: Optional[Dict[str, Any]] = Field(
        None,
        example={
            "name": "Sales Manager",
            "contact_number": "+91XXXXXXXXXX"
        }
    )

    created_at: datetime
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


#----------- CREDITS ----------------
class CreditsOut(BaseModel):
    credits_id: str
    subscription_id: str
    sub_id: str
    plan_id: str

    total_resume_credits: int
    used_resume_credits: int

    total_job_post_credits: int
    used_job_post_credits: int

    total_login_credits: int
    used_login_credits: int

    created_at: datetime
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True