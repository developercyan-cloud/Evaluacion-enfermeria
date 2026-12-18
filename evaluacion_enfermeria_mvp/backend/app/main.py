import json, os, io, random, hmac
from pathlib import Path
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import inspect, text
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch

from .database import Base, engine, get_db
from .models import Candidate, Attempt, Answer, ProfileDecision, ScholarshipSpin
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
# One-time transition cleanup: remove scholarship application records and private uploads.
# Keep scholarship_spins untouched so each candidate retains their awarded percentage.
_private_dir = Path(os.getenv("PRIVATE_DOCUMENTS_DIR", "").strip()) if os.getenv("PRIVATE_DOCUMENTS_DIR", "").strip() else None
with engine.begin() as connection:
    existing_tables = set(inspect(connection).get_table_names())
    for table in ("scholarship_payments", "scholarship_documents"):
        if table in existing_tables and _private_dir is not None:
            for row in connection.execute(text(f"SELECT stored_name FROM {table}")).mappings():
                filename = row.get("stored_name")
                if filename:
                    candidate_file = (_private_dir / Path(filename).name).resolve()
                    if candidate_file.parent == _private_dir.resolve() and candidate_file.is_file():
                        try:
                            candidate_file.unlink()
                        except OSError as exc:
                            print(f"SCHOLARSHIP_FILE_CLEANUP_WARNING: {type(exc).__name__}", flush=True)
    for table in ("scholarship_payments", "scholarship_documents", "scholarship_reviews", "scholarship_applications"):
        if table in existing_tables:
            connection.execute(text(f"DELETE FROM {table}"))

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
