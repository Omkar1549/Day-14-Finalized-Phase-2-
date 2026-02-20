import os
import shutil
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, BackgroundTasks, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware # नवीन ॲड केलेलं
from sqlalchemy.orm import Session
from typing import List

# Internal Module Imports
try:
    from . import models, schemas, database, auth_utils, ai_service, utils
except ImportError:
    import models, schemas, database, auth_utils, ai_service, utils

# Create database tables
models.Base.metadata.create_all(bind=database.engine)

app = FastAPI(
    title="Job Portal Pro: Phase 3 War Mode ⚔️",
    description="Backend for AI Job Portal - Now with Frontend Integration support",
    version="1.5.0"
)

# --- DAY 15: CORS MIDDLEWARE ---
# हे तुझ्या React frontend ला (localhost:3000) बॅकएंडशी बोलण्याची परवानगी देते.
origins = [
    "http://localhost:3000", # Standard React
    "http://localhost:5173", # Vite (नवीन React version)
    "http://127.0.0.1:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"], # GET, POST, PUT, DELETE सर्वांना परवानगी
    allow_headers=["*"],
)

UPLOAD_DIR = "uploads"
if not os.path.exists(UPLOAD_DIR):
    os.makedirs(UPLOAD_DIR)

# --- BACKGROUND TASK ---
async def process_ai_analysis(app_id: int, file_path: str, job_description: str, db: Session):
    """Extracted text from PDF and gets AI feedback in the background."""
    resume_text = utils.extract_text_from_pdf(file_path)
    if resume_text:
        ai_report = await ai_service.match_resume_with_ai(job_description, resume_text)
        db_app = db.query(models.Application).filter(models.Application.id == app_id).first()
        if db_app:
            db_app.ai_analysis = ai_report
            db_app.resume_text = resume_text[:1000] # Save a snippet
            db.commit()

# --- AUTH & REGISTRATION ---
@app.post("/register", response_model=schemas.UserOut)
def register(user: schemas.UserCreate, db: Session = Depends(database.get_db)):
    db_user = db.query(models.User).filter(models.User.email == user.email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered!")
    new_user = models.User(email=user.email, hashed_password=auth_utils.hash_password(user.password))
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.post("/login", response_model=schemas.Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(database.get_db)):
    user = db.query(models.User).filter(models.User.email == form_data.username).first()
    if not user or not auth_utils.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=403, detail="Invalid credentials!")
    access_token = auth_utils.create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}

# --- JOB MANAGEMENT ---
@app.post("/jobs/", response_model=schemas.JobResponse)
def create_job(job: schemas.JobCreate, db: Session = Depends(database.get_db), current_user: models.User = Depends(auth_utils.get_current_user)):
    new_job = models.Job(**job.dict(), owner_id=current_user.id)
    db.add(new_job)
    db.commit()
    db.refresh(new_job)
    return new_job

@app.get("/jobs/", response_model=List[schemas.JobResponse])
def list_jobs(db: Session = Depends(database.get_db)):
    return db.query(models.Job).all()

# --- THE PDF APPLY FEATURE (Day 13-14) ---
@app.post("/jobs/{job_id}/apply-with-file")
async def apply_with_resume_file(
    job_id: int,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth_utils.get_current_user)
):
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files allowed! ❌")

    # Save physical file
    file_path = os.path.join(UPLOAD_DIR, f"{current_user.id}_{job_id}_{file.filename}")
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    job = db.query(models.Job).filter(models.Job.id == job_id).first()
    if not job: raise HTTPException(status_code=404, detail="Job not found")

    # Create record
    new_app = models.Application(
        job_id=job.id,
        candidate_id=current_user.id,
        resume_filename=file.filename,
        ai_analysis="Processing... 🔄"
    )
    db.add(new_app)
    db.commit()
    db.refresh(new_app)

    # Start AI analysis in background
    background_tasks.add_task(process_ai_analysis, new_app.id, file_path, job.description, db)

    return {"status": "Success", "application_id": new_app.id, "message": "Resume uploaded! AI is analyzing..."}

# --- ADMIN DASHBOARD (Day 14) ---
@app.get("/admin/jobs/{job_id}/applications", response_model=List[schemas.ApplicationOut])
def get_job_applications(
    job_id: int, 
    db: Session = Depends(database.get_db), 
    current_admin: models.User = Depends(auth_utils.admin_required)
):
    """Admins can see all applications for a specific job with AI scores."""
    return db.query(models.Application).filter(models.Application.job_id == job_id).all()

@app.get("/admin/users", response_model=List[schemas.UserOut])
def list_users(db: Session = Depends(database.get_db), current_admin: models.User = Depends(auth_utils.admin_required)):
    return db.query(models.User).all()

# --- AI UTILS ---
@app.get("/ai/generate-description")
async def get_ai_description(job_title: str):
    return {"description": await ai_service.generate_job_description(job_title)}

@app.get("/")
def root():
    return {
        "status": "Healthy",
        "phase": "Day 15: Interview War Mode ⚔️",
        "frontend_bridge": "CORS Enabled for React",
        "ai_status": "Connected to Gemini 2.5 Flash"
    }