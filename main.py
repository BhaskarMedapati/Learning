#app/main.py

from fastapi import FastAPI
from database import engine, Base
from app.routers import plans , credits_pricing, subscriptions , payments, emi_policies, credits

from app.utils.exception_handling import register_exception_handlers
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")
 
register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # for testing
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup():
    Base.metadata.create_all(bind=engine)
 


app.include_router(plans.router)
app.include_router(credits_pricing.router)
app.include_router(subscriptions.router)
app.include_router(payments.router)
app.include_router(emi_policies.router)
app.include_router(credits.router)


############################
#;vjkhao;vln;lmn;oigujq[poirgvjkf;aoli]