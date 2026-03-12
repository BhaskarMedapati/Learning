#app/database.py 

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
 
# MySQL Connection String
SQLALCHEMY_DATABASE_URL = f"mysql+pymysql://root:root@localhost/robngrab" 

# SQLAlchemy setup
engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

#Base class for models
Base = declarative_base()

#Dependency for DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()