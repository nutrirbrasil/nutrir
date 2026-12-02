"""
Assinatura paga (Stripe). Fluxo: o app pede uma página de pagamento
(`create_checkout`), a pessoa paga no Stripe e a situação volta por dois
caminhos, a volta para o app (`sync_checkout`) e o webhook. Nos dois, o que
vale é a assinatura lida do próprio Stripe, nunca o que o navegador disser.

Com BILLING_ENABLED=false (padrão) nada é cobrado nem bloqueado.
"""
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from backend.app import supabase_client
from backend.app.auth import CurrentUser, CurrentUserDep
from backend.app.config import get_settings
from backend.app.services import stripe_api

logger = logging.getLogger(__name__)

_TABLE = "subscriptions"
_FIELDS = (
    "user_id,stripe_customer_id,stripe_subscription_id,status,billing_cycle,"
    "current_period_end,cancel_at_period_end"
)
# Só estes liberam o app.
ACCESS_STATUSES = {"active", "trialing"}
# Renovação que falhou: o app fica bloqueado, mas a assinatura ainda existe. Pagando
# no prazo definido no Stripe o acesso volta, senão ela é cancelada.
PENDING_STATUSES = {"past_due", "unpaid"}
# Assinatura que existe e ainda pode cobrar: não se abre outra por cima.
LIVE_STATUSES = ACCESS_STATUSES | PENDING_STATUSES
# Telas para onde o Stripe pode devolver a pessoa. Lista fechada: o navegador
# nunca escolhe o endereço.
RETURN_PATHS = {"onboarding": "/onboarding", "plano": "/plano"}

UNAVAILABLE = "O pagamento está indisponível agora. Tente de novo em instantes."


def enabled() -> bool:
    return get_settings().billing_enabled


def is_admin(user: CurrentUser) -> bool:
    return user.email == get_settings().admin_email


def get_subscription(user: CurrentUser) -> dict | None:
    """Com o token da própria pessoa: o RLS só deixa ler a linha dela."""
    rows = supabase_client.select(
        _TABLE, user.token, {"select": _FIELDS, "user_id": f"eq.{user.id}", "limit": "1"}
    )
    return rows[0] if rows else None


def has_access(user: CurrentUser) -> bool:
    if not enabled() or is_admin(user):
        return True
    row = get_subscription(user)
    return bool(row and row.get("status") in ACCESS_STATUSES)


def require_subscription(user: CurrentUser = CurrentUserDep) -> None:
    """Trava das rotas pagas (ver main.py). 402 = falta assinar."""
    if not has_access(user):
        raise HTTPException(status_code=402, detail="Assine o Nootr para usar essa função.")


def status(user: CurrentUser) -> dict:
    row = (get_subscription(user) or {}) if enabled() else {}
    paid = row.get("status") in ACCESS_STATUSES
    live = row.get("status") in LIVE_STATUSES
    admin = is_admin(user)
    return {
        "enabled": enabled(),
        "active": not enabled() or paid or admin,
        "payment_pending": row.get("status") in PENDING_STATUSES and not admin,
        "is_admin": admin,
        "can_manage": bool(row.get("stripe_subscription_id")),
        "status": row.get("status"),
        "billing_cycle": row.get("billing_cycle") if live else None,
        "current_period_end": row.get("current_period_end") if live else None,
        "cancel_at_period_end": bool(live and row.get("cancel_at_period_end")),
    }


def current_status(user: CurrentUser) -> dict:
    """Situação para a tela. Com pagamento pendente, pergunta ao Stripe antes:
    quem acabou de pagar é liberado mesmo que o aviso (webhook) atrase."""
    result = status(user)
    if not result["payment_pending"]:
        return result
    row = get_subscription(user) or {}
    try:
        refresh_subscription(row["stripe_subscription_id"])
    except (KeyError, stripe_api.StripeError, supabase_client.SupabaseError):
        logger.exception("Não foi possível reler a assinatura pendente")
        return result
    return status(user)


# ---------- página de pagamento e portal ----------

def _price_ids() -> dict[str, str]:
    settings = get_settings()
    return {"mensal": settings.stripe_price_monthly, "anual": settings.stripe_price_annual}


def _ensure_customer(user: CurrentUser) -> str:
    row = get_subscription(user)
    if row:
        return row["stripe_customer_id"]
    customer = stripe_api.request(
        "POST", "/customers",
        {"email": user.email, "metadata": {"user_id": user.id}},
        idempotency_key=f"nootr-customer-{user.id}",
    )
    supabase_client.service_upsert(
        _TABLE, {"user_id": user.id, "stripe_customer_id": customer["id"]}, on_conflict="user_id"
    )
    return customer["id"]


def _subscriptions_of(customer: str) -> list[dict[str, Any]]:
    found = stripe_api.request("GET", "/subscriptions", {"customer": customer, "status": "all", "limit": 20})
    return found.get("data", [])


def create_checkout(user: CurrentUser, cycle: str, return_to: str) -> str:
    price = _price_ids().get(cycle)
    if not price:
        logger.error("Preço do plano %s não configurado (STRIPE_PRICE_MONTHLY/ANNUAL)", cycle)
        raise HTTPException(status_code=503, detail=UNAVAILABLE)
    customer = _ensure_customer(user)
    # Pergunta ao Stripe antes: duas abas ou um aviso atrasado não podem virar
    # duas cobranças.
    for subscription in _subscriptions_of(customer):
        if subscription.get("status") in LIVE_STATUSES:
            apply_subscription(subscription)
            pending = subscription.get("status") in PENDING_STATUSES
            raise HTTPException(status_code=409, detail=(
                "Você tem um pagamento pendente. Atualize a página para resolver."
                if pending else "Você já tem uma assinatura ativa."
            ))
    back = f"{get_settings().app_url.rstrip('/')}{RETURN_PATHS[return_to]}"
    session = stripe_api.request("POST", "/checkout/sessions", {
        "mode": "subscription",
        "customer": customer,
        "client_reference_id": user.id,
        "line_items": [{"price": price, "quantity": 1}],
        "subscription_data": {"metadata": {"user_id": user.id}},
        "allow_promotion_codes": True,
        "locale": "pt-BR",
        # {CHECKOUT_SESSION_ID} é preenchido pelo Stripe.
        "success_url": f"{back}?checkout=success&session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{back}?checkout=cancel",
    })
    return session["url"]


def _portal_session(customer: str, flow: dict[str, Any] | None = None) -> str:
    # "portal=voltou": na volta o app relê a assinatura, sem depender do webhook.
    back = f"{get_settings().app_url.rstrip('/')}/plano?portal=voltou"
    if flow:
        flow = {**flow, "after_completion": {"type": "redirect", "redirect": {"return_url": back}}}
    session = stripe_api.request("POST", "/billing_portal/sessions", {
        "customer": customer, "return_url": back, "locale": "pt-BR", "flow_data": flow,
    })
    return session["url"]


def create_portal(user: CurrentUser) -> str:
    """Página do Stripe para trocar de plano, trocar o cartão e cancelar."""
    row = get_subscription(user)
    if not row:
        raise HTTPException(status_code=404, detail="Você ainda não tem uma assinatura.")
    return _portal_session(row["stripe_customer_id"])


def upgrade_url(user: CurrentUser) -> str:
    """Do mensal para o anual: abre a confirmação do Stripe, que mostra o valor
    já com o que sobrou do mês pago abatido. Nada muda sem a pessoa confirmar."""
    unavailable = HTTPException(
        status_code=409, detail="A troca para o anual não está disponível agora. Atualize a página."
    )
    row = get_subscription(user) or {}
    price = _price_ids()["anual"]
    if row.get("status") != "active" or row.get("billing_cycle") != "mensal" or not price:
        raise unavailable
    subscription = stripe_api.request("GET", f"/subscriptions/{row['stripe_subscription_id']}")
    if subscription.get("status") != "active" or _cycle(subscription) != "mensal":
        apply_subscription(subscription)
        raise unavailable
    item = _items(subscription)[0]["id"]
    return _portal_session(row["stripe_customer_id"], {
        "type": "subscription_update_confirm",
        "subscription_update_confirm": {
            "subscription": subscription["id"],
            "items": [{"id": item, "price": price, "quantity": 1}],
        },
    })


def refreshed_status(user: CurrentUser) -> dict:
    """Relê a assinatura no Stripe, para a volta do portal."""
    row = (get_subscription(user) or {}) if enabled() else {}
    if row.get("stripe_subscription_id"):
        refresh_subscription(row["stripe_subscription_id"])
    return status(user)


def pending_payment_url(user: CurrentUser) -> str:
    """Fatura em aberto no Stripe, onde dá para pagar na hora (com outro cartão,
    se precisar). Sem fatura para pagar, abre o portal."""
    row = get_subscription(user) or {}
    if row.get("status") not in PENDING_STATUSES:
        raise HTTPException(status_code=409, detail="Não há pagamento pendente. Atualize a página.")
    subscription = stripe_api.request(
        "GET", f"/subscriptions/{row['stripe_subscription_id']}", {"expand": ["latest_invoice"]}
    )
    invoice = subscription.get("latest_invoice")
    if isinstance(invoice, dict) and invoice.get("status") == "open" and invoice.get("hosted_invoice_url"):
        return invoice["hosted_invoice_url"]
    return create_portal(user)


# ---------- situação da assinatura ----------

def _items(subscription: dict[str, Any]) -> list[dict[str, Any]]:
    return (subscription.get("items") or {}).get("data") or []


def _period_end(subscription: dict[str, Any]) -> str | None:
    # Versões novas da API do Stripe guardam a data no item, as antigas na assinatura.
    stamp = subscription.get("current_period_end")
    if not stamp and _items(subscription):
        stamp = _items(subscription)[0].get("current_period_end")
    return datetime.fromtimestamp(int(stamp), tz=timezone.utc).isoformat() if stamp else None


def _cycle(subscription: dict[str, Any]) -> str | None:
    prices = {price: cycle for cycle, price in _price_ids().items() if price}
    for item in _items(subscription):
        cycle = prices.get((item.get("price") or {}).get("id"))
        if cycle:
            return cycle
    return None


def apply_subscription(subscription: dict[str, Any]) -> None:
    """Grava no banco a assinatura como o Stripe a descreve. Pode repetir sem problema."""
    cycle = _cycle(subscription)
    if not cycle:
        logger.warning("Assinatura %s ignorada: preço que não é do Nootr", subscription.get("id"))
        return
    customer = subscription.get("customer")
    user_id = (subscription.get("metadata") or {}).get("user_id")
    key = {"user_id": f"eq.{user_id}"} if user_id else {"stripe_customer_id": f"eq.{customer}"}
    rows = supabase_client.service_select(_TABLE, {"select": _FIELDS, **key, "limit": "1"})
    current = rows[0] if rows else None
    user_id = user_id or (current or {}).get("user_id")
    if not user_id:
        logger.warning("Assinatura %s sem usuário conhecido", subscription.get("id"))
        return
    # Aviso atrasado de uma assinatura antiga não pode derrubar a que está valendo.
    if (
        current
        and current.get("stripe_subscription_id") not in (None, subscription["id"])
        and current.get("status") in LIVE_STATUSES
        and subscription.get("status") not in LIVE_STATUSES
    ):
        return
    try:
        supabase_client.service_upsert(_TABLE, {
            "user_id": user_id,
            "stripe_customer_id": customer,
            "stripe_subscription_id": subscription["id"],
            "status": subscription.get("status"),
            "billing_cycle": cycle,
            "current_period_end": _period_end(subscription),
            "cancel_at_period_end": bool(
                subscription.get("cancel_at_period_end") or subscription.get("cancel_at")
            ),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }, on_conflict="user_id")
    except supabase_client.SupabaseError as exc:
        if "23503" in exc.detail:  # conta já excluída: não há o que gravar
            return
        raise


def refresh_subscription(subscription_id: str) -> None:
    apply_subscription(stripe_api.request("GET", f"/subscriptions/{subscription_id}"))


def sync_checkout(user: CurrentUser, session_id: str) -> None:
    """Na volta do pagamento: confirma no Stripe sem esperar o webhook."""
    session = stripe_api.request("GET", f"/checkout/sessions/{session_id}")
    if session.get("client_reference_id") != user.id:
        raise HTTPException(status_code=404, detail="Pagamento não encontrado.")
    if session.get("status") == "complete" and session.get("subscription"):
        refresh_subscription(session["subscription"])


def handle_event(event: dict[str, Any]) -> None:
    """Avisos do webhook. Sempre relê a assinatura no Stripe: os avisos podem
    chegar fora de ordem."""
    kind = event.get("type", "")
    data = (event.get("data") or {}).get("object") or {}
    if kind == "checkout.session.completed" and data.get("subscription"):
        refresh_subscription(data["subscription"])
    elif kind.startswith("customer.subscription.") and data.get("id"):
        refresh_subscription(data["id"])


def cancel_before_account_deletion(user: CurrentUser) -> None:
    """Excluir a conta tem que parar a cobrança. Se não der para cancelar, a
    exclusão não segue, senão o cartão continuaria sendo cobrado."""
    if not get_settings().stripe_secret_key:
        return
    row = get_subscription(user)
    if not row:
        return
    try:
        for subscription in _subscriptions_of(row["stripe_customer_id"]):
            if subscription.get("status") not in ("canceled", "incomplete_expired"):
                stripe_api.request("DELETE", f"/subscriptions/{subscription['id']}")
    except stripe_api.StripeError as exc:
        logger.exception("Não foi possível cancelar a assinatura antes de excluir a conta")
        raise HTTPException(
            status_code=502,
            detail="Não conseguimos cancelar sua assinatura, então a conta não foi excluída. "
                   "Tente de novo em instantes.",
        ) from exc
