from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
from db import Violation, SessionLocal, init_db
from datetime import datetime
import shutil
from pathlib import Path
from ultralytics import YOLO
import cv2
import logging
import os

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create uploads directory
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

# Mount uploads folder
app.mount("/static", StaticFiles(directory=str(UPLOAD_DIR)), name="static")

# Initialize database and YOLO model
init_db()
yolo_model = None

@app.on_event("startup")
async def startup_event():
    global yolo_model
    try:
        yolo_model = YOLO("yolov8n.pt")
        logger.info("YOLO model loaded successfully")
    except Exception as e:
        logger.error(f"Failed to load YOLO model: {str(e)}")
        # For demo purposes, we'll continue without the model
        yolo_model = None

# Database dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Pydantic model for Violation
class ViolationResponse(BaseModel):
    id: int
    filename: str
    violation_type: str
    confidence: float
    image_url: str
    timestamp: datetime

    class Config:
        from_attributes = True  # Pydantic V2

class BoundingBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float
    label: str

class ImageResponse(BaseModel):
    image_url: str
    boxes: List[BoundingBox]

@app.get("/")
def home():
    return {"message": "Traffic Violation Detection Backend running ✅"}

@app.post("/upload", response_model=ViolationResponse)
async def upload_file(file: UploadFile = File(...), db: Session = Depends(get_db)):
    try:
        # Validate file type
        if not file.content_type.startswith('image/'):
            raise HTTPException(status_code=400, detail="File must be an image")
        
        # Create unique filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_extension = Path(file.filename).suffix
        unique_filename = f"{timestamp}_{file.filename}"
        file_path = UPLOAD_DIR / unique_filename
        
        logger.info(f"Uploading file: {unique_filename}")
        
        # Save uploaded file
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        violation_type = "None"
        confidence = 0.0
        
        # Process with YOLO if available
        if yolo_model:
            try:
                results = yolo_model(str(file_path))
                detected_objects = []
                
                for r in results:
                    for box in r.boxes:
                        cls = r.names[int(box.cls[0])]
                        conf = float(box.conf[0])
                        if conf > 0.5:
                            detected_objects.append({
                                "class": cls, 
                                "confidence": conf, 
                                "box": box.xyxy[0].tolist()
                            })
                
                # Check for violations
                motorcycles = [obj for obj in detected_objects if obj["class"] == "motorcycle"]
                persons = [obj for obj in detected_objects if obj["class"] == "person"]
                
                # Helmet detection logic
                if motorcycles and persons:
                    for person in persons:
                        for motorcycle in motorcycles:
                            person_box = person["box"]
                            moto_box = motorcycle["box"]
                            # Check if person is near motorcycle
                            if (abs(person_box[0] - moto_box[0]) < 100 and
                                abs(person_box[1] - moto_box[1]) < 100):
                                violation_type = "Helmet Missing"
                                confidence = max(person["confidence"], motorcycle["confidence"])
                                break
                
                # Triple riding detection
                if motorcycles and len(persons) >= 3:
                    violation_type = "Triple Riding"
                    confidence = max([p["confidence"] for p in persons])
                    
            except Exception as e:
                logger.error(f"YOLO processing error: {str(e)}")
        
        # Create violation record
        violation = Violation(
            filename=unique_filename,
            violation_type=violation_type,
            confidence=confidence,
            image_url=f"/static/{unique_filename}",
            timestamp=datetime.now()
        )
        
        db.add(violation)
        db.commit()
        db.refresh(violation)
        
        logger.info(f"Violation saved: {violation.id}, {violation.filename}")
        return violation
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Upload error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

@app.get("/violations", response_model=List[ViolationResponse])
def get_violations(db: Session = Depends(get_db)):
    try:
        violations = db.query(Violation).order_by(Violation.timestamp.desc()).all()
        logger.info(f"Fetched {len(violations)} violations")
        return violations
    except Exception as e:
        logger.error(f"Get violations error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch violations: {str(e)}")

@app.get("/violations/{violation_id}", response_model=ViolationResponse)
def get_violation(violation_id: int, db: Session = Depends(get_db)):
    try:
        violation = db.query(Violation).filter(Violation.id == violation_id).first()
        if not violation:
            raise HTTPException(status_code=404, detail="Violation not found")
        
        logger.info(f"Fetched violation: {violation_id}")
        return violation
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get violation error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch violation: {str(e)}")

@app.delete("/violations/{violation_id}")
def delete_violation(violation_id: int, db: Session = Depends(get_db)):
    try:
        violation = db.query(Violation).filter(Violation.id == violation_id).first()
        if not violation:
            raise HTTPException(status_code=404, detail="Violation not found")
        
        # Delete associated file
        file_path = UPLOAD_DIR / violation.filename
        if file_path.exists():
            file_path.unlink()
        
        # Delete annotated file if exists
        annotated_path = UPLOAD_DIR / f"annotated_{violation.filename}"
        if annotated_path.exists():
            annotated_path.unlink()
        
        db.delete(violation)
        db.commit()
        
        logger.info(f"Deleted violation: {violation_id}")
        return {"message": f"Violation {violation_id} deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Delete violation error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to delete violation: {str(e)}")

@app.get("/image/{violation_id}", response_model=ImageResponse)
async def get_image(violation_id: int, db: Session = Depends(get_db)):
    try:
        violation = db.query(Violation).filter(Violation.id == violation_id).first()
        if not violation:
            raise HTTPException(status_code=404, detail="Violation not found")
        
        if not yolo_model:
            # Return original image if YOLO not available
            return ImageResponse(
                image_url=f"http://localhost:8000{violation.image_url}",
                boxes=[]
            )
        
        # Get original image path
        original_path = UPLOAD_DIR / violation.filename
        if not original_path.exists():
            raise HTTPException(status_code=404, detail="Image file not found")
        
        # Run YOLO detection
        results = yolo_model(str(original_path))
        annotated_img = results[0].plot()
        
        # Save annotated image
        annotated_filename = f"annotated_{violation.filename}"
        annotated_path = UPLOAD_DIR / annotated_filename
        cv2.imwrite(str(annotated_path), annotated_img)
        
        # Extract bounding boxes
        boxes = []
        for box in results[0].boxes:
            if float(box.conf[0]) > 0.5:
                coords = box.xyxy[0].tolist()
                boxes.append(BoundingBox(
                    x1=coords[0],
                    y1=coords[1],
                    x2=coords[2],
                    y2=coords[3],
                    label=f"{results[0].names[int(box.cls[0])]} ({float(box.conf[0]):.2f})"
                ))
        
        logger.info(f"Generated image for violation: {violation_id}, {len(boxes)} boxes")
        
        return ImageResponse(
            image_url=f"http://localhost:8000/static/{annotated_filename}",
            boxes=boxes
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Image fetch error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch image: {str(e)}")

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "yolo_loaded": yolo_model is not None,
        "uploads_dir": str(UPLOAD_DIR),
        "uploads_exist": UPLOAD_DIR.exists()
    }