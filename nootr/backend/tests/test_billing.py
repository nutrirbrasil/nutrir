"""Pagamento (Stripe): assinatura do webhook, bloqueio de quem não assinou,
página de pagamento e gravação da situação. Nada toca a rede."""
import hashlib
import hmac
import json
import time

import pytest
from fastapi.testclient import TestClient

from backend.app import supabase_client
from backend.app.auth import CurrentUser, get_current_user
from backend.app.config import get_settings
from backend.app.main import app
from backend.app.services import billing, repository, stripe_api

SECRET = "whsec_teste"


class FakeStripe:
    def __init__(self):
        self.calls: list[tuple[str, str, dict]] = []
        self.subscriptions: dict[str, dict] = {}
        self.sessions: dict[str, dict] = {}
        self.fail = False

    def __call__(self, method, path, params=None, idempotency_key=None):
        if self.fail:
            raise stripe_api.StripeError(500, "fora do ar")
        self.calls.append((method, path, params or {}))
        if path == "/customers":
            return {"id": "cus_1"}
        if path == "/subscriptions":
            return {"data": [s for s in self.subscriptions.values() if s["customer"] == params["customer"]]}
        if path.startswith("/subscriptions/"):
            return self.subscriptions[path.rsplit("/", 1)[1]]
        if path == "/checkout/sessions":
            return {"url": "https://checkout.stripe.test/pagina"}
        if path.startswith("/checkout/sessions/"):
            return self.sessions[path.rsplit("/", 1)[1]]
        if path == "/billing_portal/sessions":
            return {"url": "https://billing.stripe.test/portal"}
        raise AssertionError(f"chamada inesperada {method} {path}")


def subscription(sub_id="sub_1", status="active", price="price_mes", user="u1", customer="cus_1"):
    return {
        "id": sub_id, "status": status, "customer": customer,
        "metadata": {"user_id": user} if user else {},
        "cancel_at_period_end": False,
        "items": {"data": [{"id": "si_1", "price": {"id": price}, "current_period_end": 1_800_000_000}]},
    }


@pytest.fixture
def table(monkeypatch):
    """Tabela `subscriptions` em memória, uma linha por usuário."""
    rows: dict[str, dict] = {}

    def select(name, token, params):
        assert name == "subscriptions"
        user_id = params["user_id"].removeprefix("eq.")
        return [dict(rows[user_id])] if user_id in rows else []

    def service_select(name, params):
        assert name == "subscriptions"
        field = "user_id" if "user_id" in params else "stripe_customer_id"
        value = params[field].removeprefix("eq.")
        return [dict(r) for r in rows.values() if r.get(field) == value]

    def service_upsert(name, row, on_conflict):
        assert name == "subscriptions" and on_conflict == "user_id"
        rows.setdefault(row["user_id"], {}).update(row)

    monkeypatch.setattr(supabase_client, "select", select)
    monkeypatch.setattr(supabase_client, "service_select", service_select)
    monkeypatch.setattr(supabase_client, "service_upsert", service_upsert)
    return rows


@pytest.fixture
def stripe(monkeypatch):
    fake = FakeStripe()
    monkeypatch.setattr(stripe_api, "request", fake)
    return fake


@pytest.fixture
def settings_on(monkeypatch):
    settings = get_settings()
    for name, value in {
        "billing_enabled": True, "stripe_secret_key": "sk_test_x", "stripe_webhook_secret": SECRET,
        "stripe_price_monthly": "price_mes", "stripe_price_annual": "price_ano",
        "app_url": "http://app.localhost:3001", "admin_email": "admin@t.com",
    }.items():
        monkeypatch.setattr(settings, name, value)
    return settings


def as_user(email="t@t.com", user_id="u1"):
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id=user_id, email=email, token="tok")
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def signed(event: dict, secret=SECRET, at=None):
    body = json.dumps(event).encode()
    stamp = int(at if at is not None else time.time())
    signature = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return body, {"stripe-signature": f"t={stamp},v1={signature}"}


# ---------- bloqueio ----------

@pytest.mark.parametrize("path", [
    "/nootr/diets/today", "/nootr/foods/search?q=arroz", "/nootr/recipes", "/nootr/stats/streak", "/nootr/noo",
])
def test_unpaid_user_is_blocked_on_paid_routes(settings_on, table, path):
    response = as_user().get(path)
    assert response.status_code == 402


@pytest.mark.parametrize("status,allowed", [
    ("active", True), ("trialing", True),
    ("past_due", False), ("canceled", False), ("unpaid", False), ("incomplete", False), ("none", False),
])
def test_access_by_status(settings_on, table, status, allowed):
    table["u1"] = {"user_id": "u1", "status": status}
    assert billing.has_access(CurrentUser(id="u1", email="t@t.com", token="tok")) is allowed


def test_admin_uses_without_paying(settings_on, table):
    assert billing.has_access(CurrentUser(id="a", email="admin@t.com", token="tok"))


def test_nobody_is_blocked_when_billing_is_off(monkeypatch):
    assert billing.has_access(CurrentUser(id="u1", email="t@t.com", token="tok"))
    body = as_user().get("/nootr/billing/status").json()
    assert body["enabled"] is False and body["active"] is True


def test_checkout_is_closed_when_billing_is_off():
    response = as_user().post("/nootr/billing/checkout", json={"cycle": "mensal", "return_to": "plano"})
    assert response.status_code == 404


# ---------- página de pagamento ----------

def test_checkout_uses_server_price_and_address(settings_on, table, stripe):
    response = as_user().post("/nootr/billing/checkout", json={"cycle": "anual", "return_to": "onboarding"})
    assert response.json() == {"url": "https://checkout.stripe.test/pagina"}
    params = next(p for m, path, p in stripe.calls if path == "/checkout/sessions")
    assert params["line_items"] == [{"price": "price_ano", "quantity": 1}]
    assert params["client_reference_id"] == "u1"
    assert params["success_url"].startswith("http://app.localhost:3001/onboarding?checkout=success")
    assert params["success_url"].endswith("session_id={CHECKOUT_SESSION_ID}")
    assert table["u1"]["stripe_customer_id"] == "cus_1"


@pytest.mark.parametrize("body", [
    {"cycle": "semanal", "return_to": "plano"},
    {"cycle": "mensal", "return_to": "https://site-de-terceiro.test"},
])
def test_checkout_refuses_unknown_plan_or_address(settings_on, table, stripe, body):
    assert as_user().post("/nootr/billing/checkout", json=body).status_code == 422
    assert stripe.calls == []


def test_checkout_never_charges_twice(settings_on, table, stripe):
    stripe.subscriptions["sub_1"] = subscription()
    table["u1"] = {"user_id": "u1", "stripe_customer_id": "cus_1", "status": "none"}
    response = as_user().post("/nootr/billing/checkout", json={"cycle": "mensal", "return_to": "plano"})
    assert response.status_code == 409
    assert not any(path == "/checkout/sessions" for _, path, _ in stripe.calls)
    assert table["u1"]["status"] == "active"


def test_stripe_failure_shows_fixed_message(settings_on, table, stripe):
    stripe.fail = True
    response = as_user().post("/nootr/billing/checkout", json={"cycle": "mensal", "return_to": "plano"})
    assert response.status_code == 502
    assert response.json()["detail"] == billing.UNAVAILABLE


# ---------- pagamento pendente (renovação que falhou) ----------

def pending(table, stripe, status="past_due"):
    table["u1"] = {"user_id": "u1", "stripe_customer_id": "cus_1", "stripe_subscription_id": "sub_1",
                   "status": status, "billing_cycle": "mensal"}
    stripe.subscriptions["sub_1"] = {
        **subscription(status=status),
        "latest_invoice": {"status": "open", "hosted_invoice_url": "https://invoice.stripe.test/f"},
    }


def test_pending_payment_blocks_the_app_but_keeps_the_subscription(settings_on, table, stripe):
    pending(table, stripe)
    client = as_user()
    assert client.get("/nootr/recipes").status_code == 402
    body = client.get("/nootr/billing/status").json()
    assert body["active"] is False and body["payment_pending"] is True
    assert body["billing_cycle"] == "mensal"


def test_pending_user_cannot_open_a_second_subscription(settings_on, table, stripe):
    pending(table, stripe)
    response = as_user().post("/nootr/billing/checkout", json={"cycle": "mensal", "return_to": "plano"})
    assert response.status_code == 409 and "pendente" in response.json()["detail"]
    assert not any(path == "/checkout/sessions" for _, path, _ in stripe.calls)


def test_pay_opens_the_open_invoice(settings_on, table, stripe):
    pending(table, stripe)
    assert as_user().post("/nootr/billing/pay").json() == {"url": "https://invoice.stripe.test/f"}


def test_pay_without_open_invoice_opens_the_portal(settings_on, table, stripe):
    pending(table, stripe)
    stripe.subscriptions["sub_1"]["latest_invoice"] = {"status": "void"}
    assert as_user().post("/nootr/billing/pay").json() == {"url": "https://billing.stripe.test/portal"}


def test_pay_is_refused_when_nothing_is_pending(settings_on, table, stripe):
    table["u1"] = {"user_id": "u1", "stripe_customer_id": "cus_1", "status": "active"}
    assert as_user().post("/nootr/billing/pay").status_code == 409
    assert stripe.calls == []


def test_status_unblocks_after_payment_even_without_webhook(settings_on, table, stripe):
    pending(table, stripe)
    stripe.subscriptions["sub_1"]["status"] = "active"  # pagou no Stripe
    body = as_user().get("/nootr/billing/status").json()
    assert body["active"] is True and body["payment_pending"] is False
    assert table["u1"]["status"] == "active"


def test_status_stays_pending_when_stripe_is_down(settings_on, table, stripe):
    pending(table, stripe)
    stripe.fail = True
    body = as_user().get("/nootr/billing/status").json()
    assert body["active"] is False and body["payment_pending"] is True


# ---------- mensal para anual ----------

def subscribed(table, stripe, cycle="mensal", status="active"):
    price = "price_mes" if cycle == "mensal" else "price_ano"
    table["u1"] = {"user_id": "u1", "stripe_customer_id": "cus_1", "stripe_subscription_id": "sub_1",
                   "status": status, "billing_cycle": cycle}
    stripe.subscriptions["sub_1"] = subscription(price=price, status=status)


def test_upgrade_opens_confirmation_with_the_annual_price(settings_on, table, stripe):
    subscribed(table, stripe)
    assert as_user().post("/nootr/billing/upgrade").json() == {"url": "https://billing.stripe.test/portal"}
    params = next(p for _, path, p in stripe.calls if path == "/billing_portal/sessions")
    flow = params["flow_data"]
    assert flow["type"] == "subscription_update_confirm"
    assert flow["subscription_update_confirm"] == {
        "subscription": "sub_1", "items": [{"id": "si_1", "price": "price_ano", "quantity": 1}],
    }
    assert params["return_url"] == "http://app.localhost:3001/plano?portal=voltou"
    assert table["u1"]["billing_cycle"] == "mensal"  # só muda depois de confirmar no Stripe


@pytest.mark.parametrize("cycle,status", [("anual", "active"), ("mensal", "past_due"), ("mensal", "canceled")])
def test_upgrade_only_for_active_monthly(settings_on, table, stripe, cycle, status):
    subscribed(table, stripe, cycle, status)
    assert as_user().post("/nootr/billing/upgrade").status_code == 409
    assert not any(path == "/billing_portal/sessions" for _, path, _ in stripe.calls)


def test_refresh_after_the_portal_reads_stripe(settings_on, table, stripe):
    subscribed(table, stripe)
    stripe.subscriptions["sub_1"] = subscription(price="price_ano")  # trocou no portal
    body = as_user().post("/nootr/billing/refresh").json()
    assert body["billing_cycle"] == "anual" and body["active"] is True


# ---------- volta do pagamento ----------

def test_sync_activates_after_payment(settings_on, table, stripe):
    stripe.subscriptions["sub_1"] = subscription(price="price_ano")
    stripe.sessions["cs_1"] = {"client_reference_id": "u1", "status": "complete", "subscription": "sub_1"}
    body = as_user().post("/nootr/billing/sync", json={"session_id": "cs_1"}).json()
    assert body["active"] is True and body["billing_cycle"] == "anual"
    assert table["u1"]["current_period_end"].startswith("2027-")


def test_sync_refuses_someone_elses_payment(settings_on, table, stripe):
    stripe.sessions["cs_1"] = {"client_reference_id": "outra", "status": "complete", "subscription": "sub_1"}
    assert as_user().post("/nootr/billing/sync", json={"session_id": "cs_1"}).status_code == 404
    assert table == {}


def test_sync_refuses_strange_session_id(settings_on, table, stripe):
    response = as_user().post("/nootr/billing/sync", json={"session_id": "cs_1/../customers"})
    assert response.status_code == 422 and stripe.calls == []


# ---------- webhook ----------

def test_webhook_updates_from_stripe_not_from_the_event(settings_on, table, stripe):
    stripe.subscriptions["sub_1"] = subscription(status="canceled")
    # O aviso diz "active" (atrasado): vale o que o Stripe responde agora.
    body, headers = signed({"type": "customer.subscription.updated",
                            "data": {"object": {"id": "sub_1", "status": "active"}}})
    assert TestClient(app).post("/nootr/billing/webhook", content=body, headers=headers).status_code == 200
    assert table["u1"]["status"] == "canceled"


@pytest.mark.parametrize("case", ["segredo errado", "antigo", "sem assinatura", "corpo trocado"])
def test_webhook_rejects_forged_calls(settings_on, table, stripe, case):
    event = {"type": "checkout.session.completed", "data": {"object": {"subscription": "sub_1"}}}
    if case == "segredo errado":
        body, headers = signed(event, secret="outro")
    elif case == "antigo":
        body, headers = signed(event, at=time.time() - 3600)
    elif case == "sem assinatura":
        body, headers = json.dumps(event).encode(), {}
    else:
        _, headers = signed(event)
        body = json.dumps({**event, "type": "outro"}).encode()
    assert TestClient(app).post("/nootr/billing/webhook", content=body, headers=headers).status_code == 400
    assert stripe.calls == [] and table == {}


def test_webhook_asks_to_retry_when_saving_fails(settings_on, table, stripe):
    stripe.fail = True
    body, headers = signed({"type": "customer.subscription.deleted", "data": {"object": {"id": "sub_1"}}})
    assert TestClient(app).post("/nootr/billing/webhook", content=body, headers=headers).status_code == 502


def test_old_cancellation_does_not_remove_current_subscription(settings_on, table):
    table["u1"] = {"user_id": "u1", "stripe_customer_id": "cus_1",
                   "stripe_subscription_id": "sub_nova", "status": "active"}
    billing.apply_subscription(subscription(sub_id="sub_velha", status="canceled"))
    assert table["u1"]["stripe_subscription_id"] == "sub_nova"
    assert table["u1"]["status"] == "active"


def test_price_from_another_product_is_ignored(settings_on, table):
    billing.apply_subscription(subscription(price="price_do_zeedo"))
    assert table == {}


def test_user_is_found_by_customer_when_metadata_is_missing(settings_on, table):
    table["u1"] = {"user_id": "u1", "stripe_customer_id": "cus_1", "status": "none"}
    billing.apply_subscription(subscription(user=None))
    assert table["u1"]["status"] == "active"


def test_deleted_account_does_not_loop_the_webhook(settings_on, table, monkeypatch):
    def gone(*_args, **_kwargs):
        raise supabase_client.SupabaseError(409, '{"code":"23503"}')

    monkeypatch.setattr(supabase_client, "service_upsert", gone)
    billing.apply_subscription(subscription())


# ---------- excluir conta ----------

def test_deleting_account_cancels_subscription_first(settings_on, table, stripe, monkeypatch):
    stripe.subscriptions["sub_1"] = subscription()
    table["u1"] = {"user_id": "u1", "stripe_customer_id": "cus_1", "status": "active"}
    deleted = []
    monkeypatch.setattr(repository, "delete_own_account", lambda user: deleted.append(user.id))
    assert as_user().delete("/nootr/profile").status_code == 200
    assert ("DELETE", "/subscriptions/sub_1", {}) in stripe.calls
    assert deleted == ["u1"]


def test_account_is_kept_when_cancellation_fails(settings_on, table, stripe, monkeypatch):
    table["u1"] = {"user_id": "u1", "stripe_customer_id": "cus_1", "status": "active"}
    stripe.fail = True
    deleted = []
    monkeypatch.setattr(repository, "delete_own_account", lambda user: deleted.append(user.id))
    assert as_user().delete("/nootr/profile").status_code == 502
    assert deleted == []


def test_stripe_form_encoding():
    assert stripe_api._form({"a": [{"b": 1, "c": True}], "d": {"e": None, "f": "x"}}) == {
        "a[0][b]": "1", "a[0][c]": "true", "d[f]": "x",
    }
