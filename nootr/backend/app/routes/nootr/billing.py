"""Rotas Nootr, assinatura e pagamento (Stripe). Regras em services/billing.py."""
import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from backend.app import supabase_client
from backend.app.auth import CurrentUser, CurrentUserDep
from backend.app.config import get_settings
from backend.app.services import billing, stripe_api
from backend.app.services.locks import one_at_a_time

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/nootr/billing", tags=["Nootr - Assinatura"])


class CheckoutBody(BaseModel):
    cycle: str = Field(pattern="^(mensal|anual)$")
    return_to: str = Field(pattern="^(onboarding|plano)$")


class SyncBody(BaseModel):
    session_id: str = Field(pattern="^cs_[A-Za-z0-9_]+$", max_length=200)


def _require_enabled() -> None:
    if not billing.enabled():
        raise HTTPException(status_code=404, detail="Pagamento não está ativado.")


def _safely(action):
    """O que der errado no Stripe ou no banco vai para o log, a tela recebe frase fixa."""
    try:
        return action()
    except (stripe_api.StripeError, supabase_client.SupabaseError) as exc:
        logger.exception("Falha no pagamento")
        raise HTTPException(status_code=502, detail=billing.UNAVAILABLE) from exc


@router.get("/status")
def get_status(user: CurrentUser = CurrentUserDep):
    return _safely(lambda: billing.current_status(user))


@router.post("/checkout")
def checkout(body: CheckoutBody, user: CurrentUser = CurrentUserDep):
    _require_enabled()
    with one_at_a_time(user.id, "pagamento"):
        return {"url": _safely(lambda: billing.create_checkout(user, body.cycle, body.return_to))}


@router.post("/sync")
def sync(body: SyncBody, user: CurrentUser = CurrentUserDep):
    _require_enabled()

    def run():
        billing.sync_checkout(user, body.session_id)
        return billing.status(user)

    return _safely(run)


@router.post("/portal")
def portal(user: CurrentUser = CurrentUserDep):
    _require_enabled()
    return {"url": _safely(lambda: billing.create_portal(user))}


@router.post("/pay")
def pay(user: CurrentUser = CurrentUserDep):
    _require_enabled()
    return {"url": _safely(lambda: billing.pending_payment_url(user))}


@router.post("/upgrade")
def upgrade(user: CurrentUser = CurrentUserDep):
    _require_enabled()
    return {"url": _safely(lambda: billing.upgrade_url(user))}


@router.post("/refresh")
def refresh(user: CurrentUser = CurrentUserDep):
    _require_enabled()
    return _safely(lambda: billing.refreshed_status(user))


@router.post("/webhook")
async def webhook(request: Request):
    """Chamado pelo Stripe, sem login: quem prova a origem é a assinatura."""
    secret = get_settings().stripe_webhook_secret
    if not secret:
        logger.error("Webhook recebido sem STRIPE_WEBHOOK_SECRET configurado")
        raise HTTPException(status_code=503, detail="Webhook não configurado.")
    payload = await request.body()
    try:
        event = stripe_api.verify_webhook(payload, request.headers.get("stripe-signature", ""), secret)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Assinatura inválida.") from exc
    # Falhou ao gravar: responde erro, e o Stripe manda o aviso de novo depois.
    await run_in_threadpool(_safely, lambda: billing.handle_event(event))
    return {"received": True}
