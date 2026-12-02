"""
Rotas Nootr, feedback enviado pelo app ("Fale com a gente").

Quem lê é o admin, em /aprovar (ver routes/nootr/admin.py). O teto diário é do
banco (migrations/2026-11-27_feedback.sql), que vale também para quem tentar
gravar direto na API do Supabase.
"""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from backend.app.auth import CurrentUser, CurrentUserDep
from backend.app.services import repository
from backend.app.supabase_client import SupabaseError

router = APIRouter(prefix="/nootr/feedback", tags=["Nootr - Feedback"])

FeedbackKind = Literal["sugestao", "problema", "elogio"]


class FeedbackIn(BaseModel):
    kind: FeedbackKind
    message: str = Field(max_length=2000)

    @field_validator("message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Escreva sua mensagem.")
        return value


@router.post("")
def send_feedback(body: FeedbackIn, user: CurrentUser = CurrentUserDep):
    try:
        repository.insert_feedback(user, body.kind, body.message)
    except SupabaseError as exc:
        if "limite de feedbacks" in exc.detail:
            raise HTTPException(
                status_code=429,
                detail="Você já enviou 10 mensagens hoje. Tente amanhã ou escreva por e-mail.",
            ) from exc
        raise HTTPException(status_code=502, detail="Não deu para enviar agora. Tente de novo.") from exc
    return {"ok": True}
