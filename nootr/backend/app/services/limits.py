"""
Limites de uso por conta. Há uma assinatura só (mensal ou anual, com os mesmos
recursos), então os tetos existem apenas onde cada uso é uma chamada de IA.
"""
from fastapi import HTTPException

# Usos de IA por dia, num contador só para o chat do Noo (cada mensagem, digitada
# ou em áudio) e para as funções manuais (cada ajuste aplicado e cada busca nova
# de "Outras opções"). A conta fica em `day_plans.noo_messages_used`, que o banco
# só deixa aumentar (o nome é de quando só o Noo contava).
DAILY_AI_USES = 20

# "Reiniciar Noo" (limpa a conversa E desfaz os ajustes do dia, ver
# routes/nootr/noo.py) pode ser feito quantas vezes a pessoa quiser, mas só
# rende +1 uso no limite do dia até esse teto, senão reiniciar vira um jeito de
# contornar o limite.
NOO_RESET_BONUS_CAP = 5

# "Outras opções" em alimento em falta: 2 buscas por alimento por dia.
AI_SEARCHES_PER_FOOD = 2

# Importação de dieta por arquivo, contada à parte: cada leitura é uma chamada de
# IA. A contagem vive em `ai_search_logs` (o usuário só consegue inserir e ler,
# não apaga), com esta chave no lugar do nome de um alimento.
IMPORTS_PER_DAY = 3
IMPORT_LOG_KEY = "__importacao__"


def daily_ai_limit(reset_count: int = 0) -> int:
    return DAILY_AI_USES + min(reset_count, NOO_RESET_BONUS_CAP)


def check_daily_ai(day_plan: dict) -> tuple[int, int]:
    """(usados, limite) do dia, levantando 403 se a pessoa já bateu o teto.
    Chamar ANTES de gastar a IA."""
    used = day_plan.get("noo_messages_used") or 0
    limit = daily_ai_limit(day_plan.get("noo_reset_count") or 0)
    if used >= limit:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Você usou seus {limit} usos de IA de hoje (chat do Noo e ajustes manuais). "
                "O limite renova amanhã, ou reinicie o Noo pra ganhar mais um (até o teto do dia)."
            ),
        )
    return used, limit
