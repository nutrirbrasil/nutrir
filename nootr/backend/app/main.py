"""
API do Nootr.
Rodar a partir de `nootr/`: uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
"""
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import get_settings
from backend.app.routes.nootr import (
    admin, billing, diets, feedback, foods, noo, preferences, profile, recipes, stats, substitutions,
)
from backend.app.services.billing import require_subscription

_docs = get_settings().api_docs

app = FastAPI(
    title="Nootr API",
    description="API do Nootr (app de substituições)",
    version="0.1.0",
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)

_cors_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
    "http://app.localhost:3001",  # app (o site de vendas é o localhost:3001, ver lib/site.ts)
] + get_settings().extra_cors_origins_list

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Funções do app: só com assinatura (ou admin), quando o pagamento está ligado.
for paid in (diets, substitutions, foods, recipes, stats, noo):
    app.include_router(paid.router, dependencies=[Depends(require_subscription)])

# Livres: quem ainda não pagou precisa criar o perfil, assinar, pedir ajuda e
# excluir a conta. O admin tem a própria trava.
for free in (profile, preferences, billing, admin, feedback):
    app.include_router(free.router)


@app.get("/")
def root():
    return {"service": "Nootr API"}


@app.get("/health")
def health():
    return {"status": "ok"}
