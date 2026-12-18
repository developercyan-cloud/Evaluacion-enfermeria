import os
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from passlib.context import CryptContext
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from .database import get_db
from .models import Candidate

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")
SECRET = os.getenv("JWT_SECRET", "development-only-change-me")
ALGORITHM = "HS256"

def hash_password(value: str) -> str:
    return pwd.hash(value)

def verify_password(value: str, hashed: str) -> bool:
    return pwd.verify(value, hashed)

def create_token(candidate_id: int):
    exp = datetime.now(timezone.utc) + timedelta(minutes=int(os.getenv("JWT_EXPIRE_MINUTES", "720")))
    return jwt.encode({"sub": str(candidate_id), "exp": exp}, SECRET, algorithm=ALGORITHM)

def current_candidate(token: str = Depends(oauth2), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET, algorithms=[ALGORITHM])
        cid = int(payload["sub"])
    except (JWTError, ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Sesión inválida o vencida")
    candidate = db.get(Candidate, cid)
    if not candidate or not candidate.active:
        raise HTTPException(status_code=401, detail="Cuenta no disponible")
    return candidate

def create_admin_token(username: str):
    exp = datetime.now(timezone.utc) + timedelta(minutes=int(os.getenv("JWT_EXPIRE_MINUTES", "720")))
    return jwt.encode({"sub": username, "role": "admin", "exp": exp}, SECRET, algorithm=ALGORITHM)

def current_admin(token: str = Depends(oauth2)):
    try:
        payload = jwt.decode(token, SECRET, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if payload.get("role") != "admin" or not username:
            raise ValueError("invalid role")
        return username
    except (JWTError, ValueError, KeyError):
        raise HTTPException(status_code=403, detail="Se requiere una sesión administrativa")
