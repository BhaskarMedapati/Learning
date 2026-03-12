 #app/models/models.py

from datetime import datetime

from sqlalchemy import (
    CheckConstraint, Column, Index, String, Integer, Date, DateTime, ForeignKey,
    Boolean, JSON, DECIMAL, Enum, Text 
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy import UniqueConstraint
from app.schemas.schemas import RecruiterStatusEnum
from database import Base,engine 


#----------------------------------PLANS ------------------------------------
class Plan(Base):
    __tablename__ = "plans"

    plan_id = Column(String(100), primary_key=True, index=True)

    plan_name = Column(String(50), nullable=False, unique=True, index=True)
    validity_days = Column(Integer, nullable=False)

    credit_structure = Column(JSON, nullable=False)

    is_emi_allowed = Column(Boolean, default=False)
    is_self_purchase = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    subscriptions = relationship("Subscription", back_populates="plan")
    pricing = relationship("CreditPricing", back_populates="plan")
    emi_policies = relationship("EMIPolicy", back_populates="plan")

#-------------------------------------CreditS Pricing --------------------------------
class CreditPricing(Base):
    __tablename__ = "credit_pricing"

    pricing_id = Column(String(100), primary_key=True, unique=True, index=True)
    plan_id = Column(String(100), ForeignKey("plans.plan_id"), nullable=True, index=True)
    credit_type = Column(
        Enum ("resume", "job_posts", "logins", name="credit_type_enum"),
        nullable=False
    )

    rate_per_credit = Column(DECIMAL(10, 2), nullable=False)  # All rate_per_credit values are stored in BASE_CURRENCY (INR)

    effective_from = Column(Date, nullable=False)
    effective_to = Column(Date, nullable=True)
    description = Column(String(255), nullable=True)

    is_active = Column(Boolean, default=True)

    created_by = Column(String(50), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_by = Column(String(50), nullable=True)
    updated_at = Column(DateTime, onupdate=func.now(), nullable=True)

    plan = relationship("Plan", back_populates="pricing")    
    
    __table_args__ = ( Index("idx_pricing_lookup", "plan_id", "credit_type", "effective_from"), ) 

    # ------------------------------------------------------------------------

    # # Audit Columns (Future Authentication Ready)

    # created_by = Column(
    #     String(20),
    #     ForeignKey("application_admin_info.employee_id"),
    #     nullable=False  # Every pricing must have creator
    # )

    # updated_by = Column(
    #     String(20),
    #     ForeignKey("application_admin_info.employee_id"),
    #     nullable=True
    # )
    # created_user = relationship( "ApplicationAdminInfo", foreign_keys=[created_by])
    # updated_user = relationship("ApplicationAdminInfo", foreign_keys=[updated_by] )
    #----------------------------------------------------------------------------


#----------------------------------- Subscriptions --------------------------------
class Subscription(Base):
    __tablename__ = "subscriptions"

    subscription_id = Column(String(100), primary_key=True, unique=True, index=True)

    sub_id = Column(String(100), nullable=False, index=True)  # tenant_id or franchise_id
    plan_id = Column(String(100), ForeignKey("plans.plan_id"), nullable=False)

    selected_resume_credits = Column(Integer, nullable=False)
    selected_job_post_credits = Column(Integer, nullable=False)
    selected_login_credits = Column(Integer, nullable=False)

    calculated_price = Column(DECIMAL(12, 2), nullable=False)

    price_breakdown_json = Column(JSON, nullable=False)

    plan_start_date = Column(Date, nullable=False)
    plan_end_date = Column(Date, nullable=False)

    subscription_status = Column(
        Enum ("PENDING", "SUBSCRIPTION_PAID","ACCOUNT_ACTIVE","EXPIRED", "SUSPENDED", name="subscription_status_enum"),
        nullable=False,
        default="PENDING"
    )

    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, onupdate=func.now(), nullable=True)

    plan = relationship("Plan", back_populates="subscriptions")
    payments = relationship("Payment", back_populates="subscription")
    emi_data = relationship("EMIData", back_populates="subscription")
    credits = relationship("Credits", back_populates="subscription", uselist=False)


#-------------------------------------Payments --------------------------------
class Payment(Base):
    __tablename__ = "payments"

    payment_id = Column(String(100), primary_key=True, unique=True, index=True)

    subscription_id = Column(String(100), ForeignKey("subscriptions.subscription_id"), nullable=False)
    # sub_id = Column(String(100), nullable=False, index=True)

    paid_amount = Column(DECIMAL(12, 2), nullable=False)
    currency = Column(String(10), nullable=False)

    payment_type = Column(
        Enum ("PREPAID", "EMI", name="payment_type_enum"),
        nullable=False
    )

    payment_mode = Column(String(50), nullable=True) # cash or online - upi , cards etc

    emi_number = Column(Integer, nullable=True)

    payment_status = Column(
        Enum ("PENDING", "SUCCESS", "FAILED", "CANCELLED", name="payment_status_enum"),
        nullable=False,
        default="PENDING"
    )  # INITIATED

    transaction_id = Column(String(255), nullable=True)
    gateway_response = Column(JSON, nullable=True)

    payment_date = Column(DateTime, server_default=func.now())
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, onupdate=func.now(), nullable=True)

    subscription = relationship("Subscription", back_populates="payments")


#------------------------------------ EMI's Tables --------------------------------

class EMIPolicy(Base):
    __tablename__ = "emi_policy"

    emi_policy_id = Column(String(100), primary_key=True, unique=True, index=True)

    subscription_id = Column(
        String(100),
        ForeignKey("subscriptions.subscription_id"),
        nullable=True,
        index=True
    )

    plan_id = Column(
        String(100),
        ForeignKey("plans.plan_id"),
        nullable=True,
        index=True
    )

    installments_json = Column(JSON, nullable=False)
    emi_gap_days = Column(Integer, default=30)

    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, onupdate=func.now(), nullable=True)

    subscription = relationship("Subscription")
    plan = relationship("Plan", back_populates="emi_policies")

    __table_args__ = (
    UniqueConstraint("subscription_id", name="uq_subscription_policy"),
)

class EMIData(Base):
    __tablename__ = "emi_data"

    emi_id = Column(String(100), primary_key=True, unique=True, index=True)

    subscription_id = Column(String(100), ForeignKey("subscriptions.subscription_id"), nullable=False)
    sub_id = Column(String(100), nullable=False, index=True)

    emi_number = Column(Integer, nullable=False)
    emi_amount = Column(DECIMAL(12, 2), nullable=False)
    due_date = Column(Date, nullable=False)

    # credits released when EMI paid
    release_resume_credits = Column(Integer, nullable=False, default=0)
    release_job_post_credits = Column(Integer, nullable=False, default=0)
    release_login_credits = Column(Integer, nullable=False, default=0)

    payment_id = Column(String(100), ForeignKey("payments.payment_id"), nullable=True)

    paid_amount = Column(DECIMAL(12, 2), nullable=True)
    paid_date = Column(DateTime, nullable=True)

    emi_status = Column(
        Enum ("PENDING", "PAID", "OVERDUE", name="emi_status_enum"),
        nullable=False,
        default="PENDING"
    )

    next_emi_date = Column(Date, nullable=True)
    next_emi_amount = Column(DECIMAL(12, 2), nullable=True)

    poc_details = Column(JSON, nullable=True)

    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, onupdate=func.now(), nullable=True)

    subscription = relationship("Subscription", back_populates="emi_data")
    payment = relationship("Payment")

    __table_args__ = (
    UniqueConstraint(
        "subscription_id",
        "emi_number",
        name="uq_subscription_emi_number"
    ),
    Index("idx_emi_lookup", "subscription_id", "emi_number")
)


#------------------------------------- Credits --------------------------------
class Credits(Base):
    __tablename__ = "credits"

    credits_id = Column(String(100), primary_key=True, unique=True, index=True)

    subscription_id = Column(String(100), ForeignKey("subscriptions.subscription_id"), nullable=False)
    sub_id = Column(String(100), nullable=False, index=True)
    plan_id = Column(String(100), ForeignKey("plans.plan_id"), nullable=False)

    total_resume_credits = Column(Integer, default=0)
    used_resume_credits = Column(Integer, default=0)

    total_job_post_credits = Column(Integer, default=0)
    used_job_post_credits = Column(Integer, default=0)

    total_login_credits = Column(Integer, default=0)
    used_login_credits = Column(Integer, default=0)

    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, onupdate=func.now(), nullable=True)

    subscription = relationship("Subscription", back_populates="credits")

    __table_args__ = (
    UniqueConstraint("subscription_id", name="uq_credits_subscription"),
)

class Role(Base):
    __tablename__ = "roles"

    role_id = Column(String(20), primary_key=True, index=True) # r001, r002
    role_name = Column(String(50), unique=True, nullable=False)
    description = Column(Text, nullable=True)

    application_admins = relationship(
        "ApplicationAdminInfo",
        back_populates="role"
    )
  

class ApplicationAdminInfo(Base):
    __tablename__ = "application_admin_info"

    # Existing Fields (KEEP)
    employee_id = Column(String(20), primary_key=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(200), unique=True, nullable=False)
    phone = Column(String(20), nullable=True)
    gender = Column(String(20), nullable=True)
    address = Column(String(255), nullable=True)
    date_of_birth = Column(DateTime, nullable=True)
    password_hash = Column(String(255), nullable=False)
    role_id = Column(String(20), ForeignKey("roles.role_id"), nullable=False)
    is_active = Column(Boolean, default=True)

    created_by = Column(
        String(20),
        ForeignKey("application_admin_info.employee_id"),
        nullable=True   # NULL for Super Admin
    )
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )

    last_login_at = Column(DateTime, nullable=True)  # Since auth handled elsewhere,Track last successful login
    account_locked = Column(Boolean, default=False)  # Optional for now #Block login access

    role = relationship("Role", back_populates="application_admins")
 
class Tenant(Base):
    __tablename__ = "tenants"

    tenant_id = Column(String(20), primary_key=True, index=True)
    tenant_type = Column(String(20), nullable=False)  # COMPANY / FREELANCER

    # Login Details
    tenant_email = Column(String(255), unique=True, nullable=False)
    tenant_password = Column(String(255), nullable=False)

    payment_id = Column(String(100), unique=True, nullable=True)

    created_by = Column(
        String(20),
        ForeignKey("application_admin_info.employee_id"),
        nullable=True
    )

    # ---------------- Compliance Fields ----------------
    cin_number = Column(String(50), nullable=True,unique=True)        # COMPANY only
    pan_number = Column(String(50), nullable=True,unique=True)        # COMPANY only
    tax_type = Column(String(50), nullable=False)
    tax_number = Column(String(100), nullable=False,unique=True)    # Mandatory for both
    id_proof_type = Column(String(50), nullable=True) # FREELANCER only
    id_proof_number = Column(String(100), nullable=True)  # FREELANCER only

    office_address = Column(String(255), nullable=False)
    poc_name = Column(String(150), nullable=False)
    poc_contact_number = Column(String(20), nullable=False)

    # ---------------- Company Details ----------------
    tenant_name = Column(String(255), nullable=True)
    authorized_person_name = Column(String(150), nullable=True)

    # ---------------- Location Details ----------------
    country = Column(String(100), nullable=False)
    state_code = Column(String(50), nullable=True)
    city = Column(String(100), nullable=True)
    postal_code = Column(String(20), nullable=True)

    country_calling_code = Column(String(10), nullable=True)
    phone_number = Column(String(20), nullable=False)

    # ---------------- Business Info ----------------
    registered_mode = Column(String(100), nullable=True)

    # ---------------- System Settings ----------------
    currency_code = Column(String(10), nullable=False)
    timezone = Column(String(100), nullable=False)

    account_status = Column(String(50), nullable=False, default="REGISTERED")
    is_active = Column(Boolean, nullable=False, default=False)

    role_id = Column(String(20), ForeignKey("roles.role_id"), nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_login_at = Column(DateTime, nullable=True)
    deletion_requested_at = Column(DateTime, nullable=True)
    deleted_at = Column(DateTime, nullable=True)

    role = relationship("Role")
    recruiters = relationship(
        "Recruiters",
        back_populates="tenant",
        cascade="all, delete-orphan"
    )

    # documents = relationship(
    #     "TenantDocument",
    #     back_populates="tenant",
    #     cascade="all, delete-orphan"
    # )


class Franchise(Base):
    __tablename__ = "franchise"

    franchise_id = Column(String(20), primary_key=True, index=True)  # FR001
    #payment_reference = Column(String(100), unique=True, nullable=False)
    payment_id = Column(String(100), unique=True, nullable=True)

    # COMPANY / FREELANCER
    franchise_type = Column(String(20), nullable=False)

    franchise_email = Column(String(255), unique=True, nullable=False)
    franchise_password = Column(String(255), nullable=False)

    franchise_name = Column(String(255), nullable=False)
    authorized_person_name = Column(String(150), nullable=True)

    # ---------------- Compliance Fields ----------------
    # COMPANY ONLY
    cin_number = Column(String(50), nullable=True, unique=True)
    pan_number = Column(String(50), nullable=True, unique=True)

    # BOTH COMPANY & FREELANCER
    tax_type = Column(String(50), nullable=False)
    tax_number = Column(String(100), nullable=False,unique=True)

    # FREELANCER ONLY
    id_proof_type = Column(String(50), nullable=True)
    id_proof_number = Column(String(100), nullable=True)

    # ---------------- Contact & Address ----------------
    office_address = Column(String(500), nullable=False)

    poc_name = Column(String(150), nullable=False)
    poc_contact_number = Column(String(20), nullable=False)

    country = Column(String(100), nullable=False)
    state_code = Column(String(50), nullable=True)
    city = Column(String(100), nullable=True)
    postal_code = Column(String(20), nullable=True)

    country_calling_code = Column(String(10), nullable=True)
    phone_number = Column(String(20), nullable=False)

    # ---------------- Business Info ----------------
    registered_mode = Column(String(100), nullable=True)
    currency_code = Column(String(10), nullable=False)
    timezone = Column(String(100), nullable=False)

    # ---------------- Account Status ----------------
    account_status = Column(String(50), default="REGISTERED")
    is_active = Column(Boolean, default=False)
    role_id = Column(String(20), ForeignKey("roles.role_id"), nullable=False)

    created_by = Column(
        String(20),
        ForeignKey("application_admin_info.employee_id"),
        nullable=False
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    last_login_at = Column(DateTime, nullable=True)
    deletion_requested_at = Column(DateTime, nullable=True)
    deleted_at = Column(DateTime, nullable=True)

    role =relationship("Role")
    # documents = relationship(
    #     "FranchiseDocument",
    #     back_populates="franchise",
    #     cascade="all, delete-orphan"
    # )
    recruiters = relationship(
        "Recruiters",
        back_populates="franchise",
        cascade="all, delete-orphan"
    )


class Recruiters(Base):
    __tablename__ = "recruiters"

    recruiter_id = Column(String(20), primary_key=True, index=True)
    owner_tenant_id = Column(
        String(20),
        ForeignKey("tenants.tenant_id", ondelete="CASCADE"),
        nullable=True,
        index=True
    )

    owner_franchise_id = Column(
        String(20),
        ForeignKey("franchise.franchise_id", ondelete="CASCADE"),
        nullable=True,
        index=True
    )
    recruiter_name = Column(String(150), nullable=False)
    recruiter_email = Column(String(255), unique=True, nullable=False)
    recruiter_password = Column(String(255), nullable=False)

    designation = Column(String(100), nullable=True)
    department = Column(String(100), nullable=True)
    employee_code = Column(String(50), nullable=True)

    country_calling_code = Column(String(10), nullable=True)
    phone_number = Column(String(20), nullable=True)

    is_active = Column(Boolean, default=True)

    account_status = Column(
        String(20),
        default=RecruiterStatusEnum.ACTIVE.value,
        nullable=False
    )

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_login_at = Column(DateTime, nullable=True)
    role_id = Column(String(20), ForeignKey("roles.role_id"), nullable=False)

    role = relationship("Role")
    tenant = relationship("Tenant", back_populates="recruiters")
    franchise = relationship("Franchise", back_populates="recruiters")


    __table_args__ = (
        CheckConstraint(
            "(owner_tenant_id IS NOT NULL AND owner_franchise_id IS NULL) OR "
            "(owner_tenant_id IS NULL AND owner_franchise_id IS NOT NULL)",
            name="check_exactly_one_owner"
        ),
    ) 
