# Mabri POS

Caja, inventario, compras y proveedores para un almacén de barrio.

## Levantar el proyecto

Requiere Python 3.12 o superior y PostgreSQL 16.

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.lock.txt
cp .env.example .env          # completa DATABASE_URL y SECRET_KEY
alembic upgrade head
python -m scripts.create_admin
uvicorn app.main:app --reload
```

Abre http://127.0.0.1:8000.

## Pruebas

```bash
pip install -r requirements-dev.txt
createdb mabri_test
TEST_DATABASE_URL=postgresql+psycopg://usuario:clave@localhost:5432/mabri_test pytest
```

Las reglas de desarrollo están en [CLAUDE.md](CLAUDE.md).
