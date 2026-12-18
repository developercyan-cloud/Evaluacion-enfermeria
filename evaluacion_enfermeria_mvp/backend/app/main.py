import json, os, io, random, uuid, hmac
import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError
from pathlib import Path
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import inspect, text
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch

from .database import Base, engine, get_db
from .models import Candidate, Attempt, Answer, ProfileDecision, ScholarshipSpin, ScholarshipApplication, ScholarshipDocument, ScholarshipReview, ScholarshipPayment
from .schemas import LoginInput, SaveAnswer, ProfileDecisionInput
from .security import hash_password, verify_password, create_token, current_candidate, create_admin_token, current_admin

Base.metadata.create_all(bind=engine)

# Safe, idempotent schema repair for databases created before consent_confirmed
# was added to ScholarshipDocument. This adds only the missing column and
# preserves every existing row and all candidate evaluation data.
with engine.begin() as connection:
    table_names = inspect(connection).get_table_names()
    if "scholarship_documents" in table_names:
        existing_columns = {column["name"] for column in inspect(connection).get_columns("scholarship_documents")}
        if "consent_confirmed" not in existing_columns:
            connection.execute(text(
                "ALTER TABLE scholarship_documents "
                "ADD COLUMN consent_confirmed BOOLEAN NOT NULL DEFAULT FALSE"
            ))
app = FastAPI(title="Evaluación privada de enfermería", version="1.0.0")

origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["GET","POST"], allow_headers=["Authorization","Content-Type"])

BANK_PATH = Path(__file__).resolve().parents[1] / "data" / "questions.json"
BANK_LOAD_ERROR = None

def load_bank():
    global BANK_LOAD_ERROR
    try:
        if not BANK_PATH.is_file():
            raise FileNotFoundError(f"No se encontró el archivo del banco: {BANK_PATH}")
        data = json.loads(BANK_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("La raíz del JSON debe ser un objeto")
        objective = data.get("objective", [])
        open_questions = data.get("open", [])
        if not isinstance(objective, list) or not isinstance(open_questions, list):
            raise ValueError("Las claves objective y open deben contener listas")
        BANK_LOAD_ERROR = None
        return {"objective": objective, "open": open_questions}
    except Exception as exc:
        BANK_LOAD_ERROR = f"{type(exc).__name__}: {exc}"
        print(f"BANK_LOAD_ERROR: {BANK_LOAD_ERROR}", flush=True)
        return {"objective": [], "open": []}

def seed_candidates(db: Session):
    configs = [
        ("CANDIDATE1_USERNAME", "CANDIDATE1_PASSWORD", "CANDIDATE1_NAME"),
        ("CANDIDATE2_USERNAME", "CANDIDATE2_PASSWORD", "CANDIDATE2_NAME"),
    ]
    for ukey, pkey, nkey in configs:
        username, password = os.getenv(ukey), os.getenv(pkey)
        if not username or not password:
            continue
        row = db.query(Candidate).filter_by(username=username).first()
        if not row:
            row = Candidate(username=username, display_name=os.getenv(nkey, username), password_hash=hash_password(password))
            db.add(row)
            db.flush()
            db.add(Attempt(candidate_id=row.id))
    db.commit()

with next(get_db()) as _db:
    seed_candidates(_db)

def get_attempt(db, candidate):
    attempt = db.query(Attempt).filter_by(candidate_id=candidate.id).first()
    if not attempt:
        attempt = Attempt(candidate_id=candidate.id)
        db.add(attempt); db.commit(); db.refresh(attempt)
    return attempt

@app.get("/health")
def health():
    bank = load_bank()
    return {
        "status": "ok",
        "objective_count": len(bank["objective"]),
        "open_count": len(bank["open"]),
        "bank_ready": len(bank["objective"]) == 150 and len(bank["open"]) == 25,
        "bank_file_exists": BANK_PATH.is_file(),
        "bank_file_size_bytes": BANK_PATH.stat().st_size if BANK_PATH.is_file() else 0,
        "bank_load_error": BANK_LOAD_ERROR
    }

@app.post("/admin/login")
def admin_login(body: LoginInput):
    admin_user = os.getenv("ADMIN_USERNAME", "")
    admin_password = os.getenv("ADMIN_PASSWORD", "")
    if not admin_user or not admin_password:
        raise HTTPException(status_code=503, detail="El acceso administrativo aún no está configurado.")
    if not hmac.compare_digest(body.username, admin_user) or not hmac.compare_digest(body.password, admin_password):
        raise HTTPException(status_code=401, detail="Credenciales administrativas incorrectas")
    return {"access_token": create_admin_token(admin_user), "token_type": "bearer", "admin": True}

@app.post("/auth/login")
def login(body: LoginInput, db: Session = Depends(get_db)):
    candidate = db.query(Candidate).filter_by(username=body.username).first()
    if not candidate or not verify_password(body.password, candidate.password_hash):
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")
    if candidate.attempt and candidate.attempt.submitted:
        return {"access_token": create_token(candidate.id), "token_type":"bearer", "submitted":True}
    return {"access_token": create_token(candidate.id), "token_type":"bearer", "submitted":False}



@app.post("/profile-decision")
def save_profile_decision(body: ProfileDecisionInput, candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    if candidate.username != "1022925238" and "MARGITH DAYAN" not in candidate.display_name.upper():
        raise HTTPException(status_code=403, detail="Esta opción no está habilitada para esta cuenta")
    row = db.query(ProfileDecision).filter_by(candidate_id=candidate.id).first()
    if row:
        row.decision = body.decision
        row.decided_at = datetime.now(timezone.utc)
    else:
        row = ProfileDecision(candidate_id=candidate.id, decision=body.decision)
        db.add(row)
    db.commit()
    return {"saved": True, "decision": row.decision}

@app.post("/scholarship-spin")
def scholarship_spin(candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    if candidate.username != "1022925238" and "MARGITH DAYAN" not in candidate.display_name.upper():
        raise HTTPException(status_code=403, detail="Esta opción no está habilitada para esta cuenta")
    row = db.query(ScholarshipSpin).filter_by(candidate_id=candidate.id).first()
    if not row:
        row = ScholarshipSpin(candidate_id=candidate.id, percentage=random.choice([40, 60]))
        db.add(row)
        db.commit()
        db.refresh(row)
    elif row.percentage not in (40, 60):
        # Repair legacy/invalid values while preserving the existing record.
        row.percentage = random.choice([40, 60])
        row.spun_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(row)
    return {"saved": True, "percentage": row.percentage}


@app.get("/scholarship-application")
def get_scholarship_application(candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    if candidate.username != "1022925238" and "MARGITH DAYAN" not in candidate.display_name.upper():
        raise HTTPException(status_code=403, detail="Esta opción no está habilitada para esta cuenta")
    spin = db.query(ScholarshipSpin).filter_by(candidate_id=candidate.id).first()
    if not spin or spin.percentage not in (40, 60):
        raise HTTPException(status_code=404, detail="No encontramos un beneficio promocional guardado para esta cuenta")
    row = db.query(ScholarshipApplication).filter_by(candidate_id=candidate.id).first()
    return {
        "candidate_name": candidate.display_name,
        "document_number": candidate.username,
        "institution": "Universidad de La Sabana",
        "program": "Pregrado Medicina (MEDICUS)",
        "modality": "Modo Alterno",
        "duration_semesters": 12,
        "semester_value_cop": 37690000,
        "discount_percentage": 40,
        "started": bool(row),
        "percentage": spin.percentage,
        "status": row.status if row else "not_started",
        "started_at": row.started_at.isoformat() if row else None,
        "updated_at": row.updated_at.isoformat() if row else None,
        "official_award": False
    }

@app.post("/scholarship-application")
def start_scholarship_application(candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    if candidate.username != "1022925238" and "MARGITH DAYAN" not in candidate.display_name.upper():
        raise HTTPException(status_code=403, detail="Esta opción no está habilitada para esta cuenta")
    spin = db.query(ScholarshipSpin).filter_by(candidate_id=candidate.id).first()
    if not spin or spin.percentage not in (40, 60):
        raise HTTPException(status_code=404, detail="No encontramos un beneficio promocional guardado para esta cuenta")
    review = db.query(ScholarshipReview).filter_by(candidate_id=candidate.id).first()
    if not review or review.status != "approved":
        raise HTTPException(status_code=403, detail="Tu expediente está pendiente de validación administrativa. No puedes continuar todavía.")
    row = db.query(ScholarshipApplication).filter_by(candidate_id=candidate.id).first()
    if not row:
        row = ScholarshipApplication(candidate_id=candidate.id, percentage=spin.percentage, status="in_progress")
        db.add(row)
        db.commit()
        db.refresh(row)
    return {
        "started": True,
        "percentage": row.percentage,
        "status": row.status,
        "started_at": row.started_at.isoformat(),
        "official_award": False,
        "message": "El proceso quedó iniciado en esta plataforma. Aún no se ha enviado ni aprobado una beca ante una institución."
    }


PRIVATE_DOCUMENTS_DIR = os.getenv("PRIVATE_DOCUMENTS_DIR", "").strip()
PRIVACY_POLICY_URL = os.getenv("PRIVACY_POLICY_URL", "").strip()
SCHOLARSHIP_DOCUMENT_DIR = Path(PRIVATE_DOCUMENTS_DIR) if PRIVATE_DOCUMENTS_DIR else None
SCHOLARSHIP_DOCUMENT_TYPES = {"selfie", "id_front", "id_back"}
MAX_SCHOLARSHIP_FILE_BYTES = 8 * 1024 * 1024

def scholarship_candidate(candidate):
    if candidate.username != "1022925238" and "MARGITH DAYAN" not in candidate.display_name.upper():
        raise HTTPException(status_code=403, detail="Esta opción no está habilitada para esta cuenta")

def document_image_type(data: bytes):
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", ".webp"
    return None, None

def validate_scholarship_image(data: bytes, document_type: str):
    """Inspect decoded image content; never trust filename or browser MIME."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            image = image.convert("RGB")
            width, height = image.size
            if width < 320 or height < 320:
                raise HTTPException(status_code=422, detail="La imagen tiene muy poca resolución. Toma una foto más nítida y cercana.")
            frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                raise HTTPException(status_code=415, detail="No se pudo leer la imagen. Vuelve a tomar la fotografía.")
            if document_type == "selfie":
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
                detector = cv2.CascadeClassifier(cascade_path)
                faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(70, 70))
                if len(faces) == 0:
                    raise HTTPException(status_code=422, detail="No detectamos un rostro en el selfie. Sube una foto frontal, con el rostro descubierto y buena iluminación.")
                if len(faces) > 1:
                    raise HTTPException(status_code=422, detail="El selfie debe mostrar únicamente a la persona titular.")
                x, y, w, h = faces[0]
                if w < 90 or h < 90:
                    raise HTTPException(status_code=422, detail="El rostro aparece demasiado pequeño. Acércate a la cámara y vuelve a tomar el selfie.")
            else:
                ratio = width / height
                if width < 600 or height < 350 or not 1.20 <= ratio <= 2.10:
                    raise HTTPException(status_code=422, detail="El archivo no parece una fotografía de una cédula o tarjeta de identidad. Sube la cara completa, en horizontal y sin recortar.")
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                if float(np.std(gray)) < 12:
                    raise HTTPException(status_code=422, detail="La imagen del documento está demasiado oscura o borrosa. Toma otra fotografía con buena iluminación.")
    except (UnidentifiedImageError, OSError, cv2.error):
        raise HTTPException(status_code=415, detail="El archivo no es una imagen válida. Sube una fotografía JPG, PNG o WEBP.")

@app.get("/admin/scholarship-review")
def admin_scholarship_review(admin: str = Depends(current_admin), db: Session = Depends(get_db)):
    candidate = db.query(Candidate).filter(
        (Candidate.username == "1022925238") | (Candidate.display_name.ilike("%MARGITH DAYAN%"))
    ).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="No se encontró el expediente")
    rows = db.query(ScholarshipDocument).filter_by(candidate_id=candidate.id).order_by(ScholarshipDocument.uploaded_at.desc()).all()
    latest = {}
    for row in rows:
        if row.document_type not in latest:
            latest[row.document_type] = {"id": row.id, "type": row.document_type, "name": row.original_name, "uploaded_at": row.uploaded_at.isoformat(), "status": row.status}
    review = db.query(ScholarshipReview).filter_by(candidate_id=candidate.id).first()
    payment = db.query(ScholarshipPayment).filter_by(candidate_id=candidate.id).first()
    return {"candidate_name": candidate.display_name, "document_number": candidate.username,
        "documents": [latest[k] for k in ("selfie", "id_front", "id_back") if k in latest],
        "documents_complete": all(k in latest for k in ("selfie", "id_front", "id_back")),
        "consent_confirmed": bool(rows) and all(next((x for x in rows if x.document_type == k), None) and next(x for x in rows if x.document_type == k).consent_confirmed for k in ("selfie", "id_front", "id_back")),
        "review_status": review.status if review else "pending",
        "reviewed_by": review.reviewed_by if review else None,
        "reviewed_at": review.reviewed_at.isoformat() if review and review.reviewed_at else None,
        "notes": review.notes if review else None, "payment": ({"id": payment.id, "name": payment.original_name, "status": payment.status, "uploaded_at": payment.uploaded_at.isoformat(), "reviewed_by": payment.reviewed_by, "reviewed_at": payment.reviewed_at.isoformat() if payment.reviewed_at else None, "notes": payment.notes} if payment else None)}

@app.get("/admin/scholarship-review/document/{document_id}")
def admin_scholarship_document(document_id: int, admin: str = Depends(current_admin), db: Session = Depends(get_db)):
    row = db.query(ScholarshipDocument).filter_by(id=document_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    if SCHOLARSHIP_DOCUMENT_DIR is None:
        raise HTTPException(status_code=503, detail="Almacenamiento privado no configurado")
    path = SCHOLARSHIP_DOCUMENT_DIR / row.stored_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="El archivo no está disponible")
    return FileResponse(path, media_type=row.content_type, filename=row.original_name)

@app.get("/admin/scholarship-payment/document")
def admin_scholarship_payment_document(admin: str = Depends(current_admin), db: Session = Depends(get_db)):
    candidate = db.query(Candidate).filter((Candidate.username == "1022925238") | (Candidate.display_name.ilike("%MARGITH DAYAN%"))).first()
    payment = db.query(ScholarshipPayment).filter_by(candidate_id=candidate.id).first() if candidate else None
    if not payment: raise HTTPException(status_code=404, detail="No hay comprobante de pago")
    if SCHOLARSHIP_DOCUMENT_DIR is None: raise HTTPException(status_code=503, detail="Almacenamiento privado no configurado")
    path = SCHOLARSHIP_DOCUMENT_DIR / payment.stored_name
    if not path.is_file(): raise HTTPException(status_code=404, detail="El comprobante no está disponible")
    return FileResponse(path, media_type=payment.content_type, filename=payment.original_name)

@app.get("/scholarship-payment")
def get_scholarship_payment(candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    scholarship_candidate(candidate)
    spin = db.query(ScholarshipSpin).filter_by(candidate_id=candidate.id).first()
    application = db.query(ScholarshipApplication).filter_by(candidate_id=candidate.id).first()
    review = db.query(ScholarshipReview).filter_by(candidate_id=candidate.id).first()
    payment = db.query(ScholarshipPayment).filter_by(candidate_id=candidate.id).first()
    if not application or not review or review.status != "approved":
        raise HTTPException(status_code=403, detail="La validación documental debe estar aprobada antes de pasar a pagos.")
    percentage = spin.percentage if spin else 40
    original = 37690000
    discount = round(original * percentage / 100)
    return {"institution": "Universidad de La Sabana", "program": "Pregrado Medicina (MEDICUS)", "modality": "Modo Alterno", "duration_semesters": 12, "percentage": percentage, "semester_value_cop": original, "discount_value_cop": discount, "final_value_cop": original-discount, "application_status": application.status, "payment": ({"id": payment.id, "name": payment.original_name, "status": payment.status, "uploaded_at": payment.uploaded_at.isoformat(), "reviewed_at": payment.reviewed_at.isoformat() if payment.reviewed_at else None, "notes": payment.notes} if payment else None), "enrollment_status": "formalized" if payment and payment.status == "approved" else "pending"}

@app.post("/scholarship-payment")
async def upload_scholarship_payment(file: UploadFile = File(...), candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    scholarship_candidate(candidate)
    review = db.query(ScholarshipReview).filter_by(candidate_id=candidate.id).first()
    application = db.query(ScholarshipApplication).filter_by(candidate_id=candidate.id).first()
    if not review or review.status != "approved" or not application:
        raise HTTPException(status_code=403, detail="Primero debe aprobarse la validación documental.")
    if SCHOLARSHIP_DOCUMENT_DIR is None: raise HTTPException(status_code=503, detail="Almacenamiento privado no configurado.")
    data = await file.read(8 * 1024 * 1024 + 1)
    if not data or len(data) > 8 * 1024 * 1024: raise HTTPException(status_code=413, detail="El comprobante debe pesar máximo 8 MB.")
    if data.startswith(b"%PDF-"): content_type, extension = "application/pdf", ".pdf"
    elif data.startswith(b"\xff\xd8\xff"): content_type, extension = "image/jpeg", ".jpg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"): content_type, extension = "image/png", ".png"
    elif len(data)>=12 and data[:4]==b"RIFF" and data[8:12]==b"WEBP": content_type, extension = "image/webp", ".webp"
    else: raise HTTPException(status_code=415, detail="Adjunta un comprobante PDF, JPG, PNG o WEBP.")
    stored_name = f"{candidate.id}_payment_{uuid.uuid4().hex}{extension}"
    try:
        SCHOLARSHIP_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)
        with (SCHOLARSHIP_DOCUMENT_DIR / stored_name).open("xb") as output: output.write(data)
    except OSError: raise HTTPException(status_code=503, detail="El almacenamiento privado no está disponible.")
    payment = db.query(ScholarshipPayment).filter_by(candidate_id=candidate.id).first()
    if payment and payment.status == "approved": raise HTTPException(status_code=409, detail="El pago ya fue aprobado y la matrícula está formalizada.")
    values = {"stored_name": stored_name, "original_name": Path(file.filename or "comprobante").name[:240], "content_type": content_type, "size_bytes": len(data), "status": "pending", "uploaded_at": datetime.now(timezone.utc), "reviewed_by": None, "reviewed_at": None, "notes": None}
    if payment:
        for key, value in values.items(): setattr(payment, key, value)
    else:
        payment = ScholarshipPayment(candidate_id=candidate.id, **values)
        db.add(payment)
    application.status = "payment_pending"
    db.commit()
    return {"uploaded": True, "status": "pending", "message": "Comprobante recibido. La matrícula espera aprobación administrativa."}

@app.post("/admin/scholarship-payment/decision")
def admin_scholarship_payment_decision(body: dict, admin: str = Depends(current_admin), db: Session = Depends(get_db)):
    decision = str(body.get("decision", "")).lower()
    if decision not in ("approved", "rejected"): raise HTTPException(status_code=400, detail="Decisión no válida.")
    candidate = db.query(Candidate).filter((Candidate.username == "1022925238") | (Candidate.display_name.ilike("%MARGITH DAYAN%"))).first()
    payment = db.query(ScholarshipPayment).filter_by(candidate_id=candidate.id).first() if candidate else None
    if not payment: raise HTTPException(status_code=404, detail="No hay comprobante para revisar.")
    payment.status = decision
    payment.reviewed_by = admin
    payment.reviewed_at = datetime.now(timezone.utc)
    payment.notes = str(body.get("notes", ""))[:1000] or None
    application = db.query(ScholarshipApplication).filter_by(candidate_id=candidate.id).first()
    if application: application.status = "enrollment_formalized" if decision == "approved" else "payment_rejected"
    db.commit()
    return {"status": decision, "enrollment_status": "formalized" if decision == "approved" else "not_formalized", "reviewed_by": admin, "reviewed_at": payment.reviewed_at.isoformat()}

@app.post("/admin/scholarship-review/decision")
def admin_scholarship_decision(body: dict, admin: str = Depends(current_admin), db: Session = Depends(get_db)):
    decision = str(body.get("decision", "")).lower()
    if decision not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="Decisión no válida")
    candidate = db.query(Candidate).filter(
        (Candidate.username == "1022925238") | (Candidate.display_name.ilike("%MARGITH DAYAN%"))
    ).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="No se encontró el expediente")
    rows = db.query(ScholarshipDocument).filter_by(candidate_id=candidate.id).order_by(ScholarshipDocument.uploaded_at.desc()).all()
    required = ("selfie", "id_front", "id_back")
    latest = {}
    for row in rows:
        if row.document_type not in latest:
            latest[row.document_type] = row
    if not all(k in latest for k in required) or not all(latest[k].consent_confirmed for k in required):
        raise HTTPException(status_code=409, detail="No se puede validar: faltan documentos o autorización")
    review = db.query(ScholarshipReview).filter_by(candidate_id=candidate.id).first()
    if not review:
        review = ScholarshipReview(candidate_id=candidate.id)
        db.add(review)
    review.status = decision
    review.reviewed_by = admin
    review.reviewed_at = datetime.now(timezone.utc)
    review.notes = str(body.get("notes", ""))[:1000] or None
    db.commit()
    return {"status": review.status, "reviewed_by": review.reviewed_by, "reviewed_at": review.reviewed_at.isoformat()}

@app.get("/scholarship-documents")
def get_scholarship_documents(candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    scholarship_candidate(candidate)
    rows = db.query(ScholarshipDocument).filter_by(candidate_id=candidate.id).order_by(ScholarshipDocument.uploaded_at.desc()).all()
    latest = {}
    latest_rows = {}
    for row in rows:
        if row.document_type not in latest:
            latest[row.document_type] = {"uploaded": True, "status": row.status, "uploaded_at": row.uploaded_at.isoformat(), "original_name": row.original_name}
            latest_rows[row.document_type] = row
    required_types = ("selfie", "id_front", "id_back")
    documents_complete = all(latest.get(kind, {}).get("uploaded", False) for kind in required_types)
    consent_confirmed = documents_complete and all(latest_rows[kind].consent_confirmed for kind in required_types)
    return {
        "candidate_name": candidate.display_name,
        "document_number": candidate.username,
        "program": "Pregrado Medicina (MEDICUS)",
        "institution": "Universidad de La Sabana",
        "modality": "Modo Alterno",
        "duration_semesters": 12,
        "semester_value_cop": 37690000,
        "discount_percentage": 40,
        "documents": {
            "selfie": latest.get("selfie", {"uploaded": False, "status": "missing"}),
            "id_front": latest.get("id_front", {"uploaded": False, "status": "missing"}),
            "id_back": latest.get("id_back", {"uploaded": False, "status": "missing"})
        },
        "documents_complete": documents_complete,
        "consent_confirmed": consent_confirmed,
        "process_status": "documents_received_pending_review" if documents_complete and consent_confirmed else "documents_incomplete",
        "review_status": (db.query(ScholarshipReview).filter_by(candidate_id=candidate.id).first().status if db.query(ScholarshipReview).filter_by(candidate_id=candidate.id).first() else "pending"),
        "upload_enabled": SCHOLARSHIP_DOCUMENT_DIR is not None and bool(PRIVACY_POLICY_URL),
        "privacy_policy_url": PRIVACY_POLICY_URL or None,
        "privacy_notice": "Los archivos se guardan en almacenamiento privado de la plataforma y no se envían a la universidad desde este sistema."
    }

@app.post("/scholarship-documents/{document_type}")
async def upload_scholarship_document(
    document_type: str,
    file: UploadFile = File(...),
    consent: str = Form(...),
    candidate: Candidate = Depends(current_candidate),
    db: Session = Depends(get_db)
):
    scholarship_candidate(candidate)
    if document_type not in SCHOLARSHIP_DOCUMENT_TYPES:
        raise HTTPException(status_code=404, detail="Tipo de documento no válido")
    if consent.lower() not in ("true", "1", "yes", "si", "sí"):
        raise HTTPException(status_code=400, detail="Debes aceptar el aviso de tratamiento de datos para continuar")
    data = await file.read(MAX_SCHOLARSHIP_FILE_BYTES + 1)
    if not data or len(data) > MAX_SCHOLARSHIP_FILE_BYTES:
        raise HTTPException(status_code=413, detail="El archivo debe pesar máximo 8 MB")
    detected_type, extension = document_image_type(data)
    if not detected_type:
        raise HTTPException(status_code=415, detail="Formato no válido. Sube una imagen JPG, PNG o WEBP.")
    validate_scholarship_image(data, document_type)
    if SCHOLARSHIP_DOCUMENT_DIR is None or not PRIVACY_POLICY_URL:
        raise HTTPException(status_code=503, detail="Configura el almacenamiento privado persistente y la política de tratamiento de datos antes de recibir documentos.")
    safe_original = Path(file.filename or "documento").name[:240]
    stored_name = f"{candidate.id}_{document_type}_{uuid.uuid4().hex}{extension}"
    try:
        SCHOLARSHIP_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)
        with (SCHOLARSHIP_DOCUMENT_DIR / stored_name).open("xb") as output:
            output.write(data)
    except OSError:
        raise HTTPException(status_code=503, detail="El almacenamiento privado no está disponible. Inténtalo más tarde.")
    row = ScholarshipDocument(candidate_id=candidate.id, document_type=document_type, stored_name=stored_name,
        original_name=safe_original, content_type=detected_type, size_bytes=len(data),
        status="awaiting_review", consent_confirmed=True)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"uploaded": True, "document_type": document_type, "status": row.status,
        "uploaded_at": row.uploaded_at.isoformat(), "message": "Archivo recibido de forma privada y pendiente de revisión."}

@app.get("/exam")
def exam(candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    bank = load_bank()
    if len(bank["objective"]) != 150 or len(bank["open"]) != 25:
        raise HTTPException(status_code=503, detail="La evaluación aún no está configurada con 150 preguntas objetivas y 25 abiertas.")
    attempt = get_attempt(db, candidate)
    saved = {a.question_id:a.answer for a in attempt.answers}
    # Never expose correct answers.
    objective = [{k:v for k,v in q.items() if k != "correct"} for q in bank["objective"]]
    spin = db.query(ScholarshipSpin).filter_by(candidate_id=candidate.id).first()
    if spin and spin.percentage not in (40, 60):
        spin.percentage = random.choice([40, 60])
        spin.spun_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(spin)
    return {"candidate":candidate.display_name, "username":candidate.username, "profile_enabled":candidate.username == "1022925238" or "MARGITH DAYAN" in candidate.display_name.upper(), "profile_decision": (db.query(ProfileDecision).filter_by(candidate_id=candidate.id).first().decision if db.query(ProfileDecision).filter_by(candidate_id=candidate.id).first() else None), "scholarship_percentage": (spin.percentage if spin else None), "objective":objective, "open":bank["open"], "answers":saved, "submitted":attempt.submitted, "open_only_mode": bool(attempt.submitted_at and not attempt.submitted)}

@app.post("/reopen-open")
def reopen_open_questions(candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    # This reopening is restricted to the Margith profile account.
    if candidate.username != "1022925238" and "MARGITH DAYAN" not in candidate.display_name.upper():
        raise HTTPException(status_code=403, detail="La reapertura no está habilitada para esta cuenta")
    attempt = get_attempt(db, candidate)
    if not attempt.submitted or not attempt.submitted_at:
        raise HTTPException(status_code=409, detail="No existe un envío previo que pueda reabrirse")
    # Keep submitted_at as the marker of a previously submitted attempt.
    # Existing objective answers remain stored and are locked by /answers.
    attempt.submitted = False
    db.commit()
    return {"reopened": True, "open_only_mode": True}

@app.post("/answers")
def save_answer(body: SaveAnswer, candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    bank = load_bank()
    valid_ids = {q["id"] for q in bank["objective"] + bank["open"]}
    if body.question_id not in valid_ids:
        raise HTTPException(status_code=404, detail="Pregunta no encontrada")
    attempt = get_attempt(db, candidate)
    if attempt.submitted:
        raise HTTPException(status_code=409, detail="La evaluación ya fue enviada y está bloqueada")
    q = next(q for q in bank["objective"] + bank["open"] if q["id"] == body.question_id)
    if attempt.submitted_at is not None and q in bank["objective"]:
        raise HTTPException(status_code=403, detail="Las 150 respuestas objetivas ya enviadas están bloqueadas y no se pueden modificar.")
    if q in bank["objective"] and body.answer not in q.get("options", {}):
        raise HTTPException(status_code=422, detail="Opción inválida")
    row = db.query(Answer).filter_by(attempt_id=attempt.id, question_id=body.question_id).first()
    if not row:
        row = Answer(attempt_id=attempt.id, question_id=body.question_id)
        db.add(row)
    row.answer = body.answer
    db.commit()
    return {"saved":True}

@app.post("/submit")
def submit(candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    bank = load_bank()
    if len(bank["objective"]) != 150 or len(bank["open"]) != 25:
        raise HTTPException(status_code=503, detail="Banco incompleto")
    attempt = get_attempt(db, candidate)
    if attempt.submitted:
        raise HTTPException(status_code=409, detail="La evaluación ya fue enviada")
    saved = {a.question_id:a.answer for a in attempt.answers}
    if attempt.submitted_at is not None:
        missing_open = [q["id"] for q in bank["open"] if not saved.get(q["id"], "").strip()]
        if missing_open:
            raise HTTPException(status_code=422, detail=f"Faltan {len(missing_open)} respuestas abiertas por completar.")
    correct = sum(1 for q in bank["objective"] if saved.get(q["id"]) == q["correct"])
    incorrect = 150 - correct
    attempt.submitted = True
    attempt.submitted_at = datetime.now(timezone.utc)
    db.commit()
    return {"submitted":True, "correct":correct, "incorrect":incorrect, "percentage":round(correct/150*100,2), "open_pending_review":25}

@app.get("/result.pdf")
def result_pdf(candidate: Candidate = Depends(current_candidate), db: Session = Depends(get_db)):
    attempt = get_attempt(db, candidate)
    if not attempt.submitted:
        raise HTTPException(status_code=403, detail="El PDF estará disponible después de enviar la evaluación")
    bank = load_bank()
    saved = {a.question_id:a.answer for a in attempt.answers}
    correct = sum(1 for q in bank["objective"] if saved.get(q["id"]) == q["correct"])
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, rightMargin=0.65*inch, leftMargin=0.65*inch, topMargin=0.65*inch, bottomMargin=0.65*inch)
    styles = getSampleStyleSheet()
    story = [Paragraph("Evaluación de selección Enfermería — Fundación Santa Fe de Bogotá", styles["Title"]), Spacer(1, 14)]
    rows = [
        ["Candidata", candidate.display_name],
        ["Usuario", candidate.username],
        ["Fecha de envío", attempt.submitted_at.strftime("%Y-%m-%d %H:%M UTC") if attempt.submitted_at else ""],
        ["Preguntas objetivas", "150"],
        ["Correctas", str(correct)],
        ["Incorrectas", str(150-correct)],
        ["Porcentaje objetivo", f"{correct/150*100:.2f}%"],
        ["Preguntas abiertas", "25 — pendientes de revisión humana"],
        ["Estado", "Evaluación completada"],
    ]
    table = Table(rows, colWidths=[2.1*inch, 4.7*inch])
    table.setStyle(TableStyle([("BACKGROUND",(0,0),(0,-1),colors.whitesmoke),("GRID",(0,0),(-1,-1),0.4,colors.lightgrey),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("PADDING",(0,0),(-1,-1),8)]))
    story += [table, Spacer(1, 16), Paragraph("Las respuestas abiertas requieren revisión humana. El porcentaje mostrado corresponde exclusivamente a las 150 preguntas objetivas y no constituye una decisión automática de contratación.", styles["BodyText"]), Spacer(1, 10), Paragraph("Su evaluación ha sido completada. El proceso de selección continuará y recibirá información a través del correo electrónico.", styles["BodyText"])]
    doc.build(story); buf.seek(0)
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition":"attachment; filename=evaluacion_enfermeria.pdf"})
