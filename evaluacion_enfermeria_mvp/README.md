# Evaluación privada de enfermería — MVP

Aplicación base React + FastAPI + PostgreSQL para dos candidatas, sin registro público ni panel administrativo para candidatas.

## Qué incluye
- Autenticación privada con dos cuentas configuradas por variables de entorno.
- Examen servido desde el backend: la clave de respuestas nunca se envía al navegador.
- 150 preguntas objetivas y 25 abiertas cargadas desde `backend/data/questions.json`.
- Guardado automático de respuestas.
- Envío único; al enviar se bloquea la edición.
- Cálculo del porcentaje únicamente sobre las 150 preguntas objetivas.
- PDF individual descargable al finalizar.
- PostgreSQL en producción; SQLite opcional para desarrollo.
- Sesiones mediante JWT.

## Importante antes de usar con candidatas
El archivo `backend/data/questions.json` se entrega como plantilla de estructura, no como banco clínicamente validado. Debe cargarse allí el banco definitivo de 150 preguntas con sus opciones y claves y las 25 preguntas abiertas, después de revisión por un profesional de enfermería. No usar el borrador de preguntas como instrumento validado ni como decisión automática de contratación.

## Ejecutar localmente

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Configura `VITE_API_URL=http://localhost:8000` en `frontend/.env`.

## Variables obligatorias
Ver `backend/.env.example`. Cambia todas las contraseñas de ejemplo y genera un `JWT_SECRET` aleatorio largo antes de desplegar.

## Railway
1. Crea un proyecto Railway con servicio PostgreSQL.
2. Despliega `backend` como servicio Python usando `backend/Procfile`.
3. Configura `DATABASE_URL` con la URL privada de PostgreSQL de Railway.
4. Configura las variables `CANDIDATE1_USERNAME`, `CANDIDATE1_PASSWORD`, `CANDIDATE1_NAME`, y equivalentes para candidata 2.
5. Configura `JWT_SECRET`, `FRONTEND_ORIGIN` y `CORS_ORIGINS`.
6. Despliega `frontend` como servicio estático o Node/Vite. Define `VITE_API_URL` con la URL HTTPS pública del backend.
7. Habilita HTTPS y prueba el flujo completo con cuentas de prueba antes de entregar credenciales.

## Formato del banco
`backend/data/questions.json`:
```json
{
  "objective": [
    {
      "id": 1,
      "module": "Fundamentos de enfermería",
      "role_focus": "common",
      "prompt": "Enunciado",
      "options": {"A": "Opción A", "B": "Opción B", "C": "Opción C", "D": "Opción D"},
      "correct": "B"
    }
  ],
  "open": [
    {"id": 1, "module": "Razonamiento clínico", "prompt": "Pregunta abierta"}
  ]
}
```
`role_focus` acepta `common`, `auxiliary` o `professional`. Las dos candidatas ven el mismo examen completo.

## Seguridad / limitaciones
- Las credenciales se configuran en variables de entorno y se guardan como hashes; no se muestran en la interfaz.
- La clave objetiva solo se usa en backend.
- Para un despliegue real, configura secretos fuertes, HTTPS, límites de intentos, copias de seguridad y política de privacidad/retención de datos.
- Este MVP no envía correos ni genera decisiones automáticas de selección.
- El banco de preguntas requiere revisión clínica y normativa colombiana antes de producción.
