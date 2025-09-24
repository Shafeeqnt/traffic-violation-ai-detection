from sqlalchemy import create_engine, Column, Integer, String, Float, TIMESTAMP
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os

# MySQL connection string
# Format: mysql+pymysql://username:password@localhost/db_name
DATABASE_URL = "mysql+pymysql://root:Shafee9744@localhost:3306/traffic_db"


engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Define table
class Violation(Base):
    __tablename__ = "violations"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255))
    violation_type = Column(String(100))
    confidence = Column(Float)
    image_url = Column(String(255))
    timestamp = Column(TIMESTAMP)

# Create tables
def init_db():
    Base.metadata.create_all(bind=engine)
