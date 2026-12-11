"""
Transporte do Claude (Anthropic) para a camada de IA do Nootr.

Os prompts, os schemas e o tratamento das respostas ficam em `gemini.py` (o
nome ficou de quando era o único provedor), porque são os mesmos qualquer que
seja o modelo. Este arquivo só faz a chamada: recebe o mesmo pedido que o
Gemini recebe (`contents` no formato dele, schema no dialeto dele) e devolve
o texto da resposta, como o Gemini devolveria. Com `IA_PROVIDER=claude`,
`gemini._generate_from_contents` entrega as chamadas de TEXTO para cá.

O Claude não recebe áudio: a transcrição (`transcribe_audio`) continua no
Gemini, ver `gemini._generate_from_contents`.

Usa o SDK oficial (`anthropic`), que já repete sozinho 408/409/429/5xx e erro
de conexão (2 vezes, com espera crescente).
"""
import logging

import anthropic

from backend.app.config import get_settings
from backend.app.services.ai import AIError

logger = logging.getLogger("nootr.ai")

# Tokens de raciocínio contam dentro de max_tokens. 16000 é folga de sobra pro
# maior caso (uma dieta inteira importada de um PDF) sem precisar de streaming.
_MAX_TOKENS = 16000

# Só vale a pena guardar em cache um prompt de sistema grande (o do Noo tem
# dezenas de milhares de caracteres e se repete a cada turno da conversa). Num
# prompt curto, o cache não chega ao tamanho mínimo e só encareceria a escrita.
_CACHE_MIN_SYSTEM_CHARS = 8000

_client: anthropic.Anthropic | None = None
_client_key: str = ""


def _get_client(api_key: str) -> anthropic.Anthropic:
    """Um cliente só por processo (reaproveita as conexões)."""
    global _client, _client_key
    if _client is None or _client_key != api_key:
        _client = anthropic.Anthropic(api_key=api_key)
        _client_key = api_key
    return _client


def to_json_schema(node):
    """Dialeto de schema do Gemini (tipos em MAIÚSCULAS) para JSON Schema.

    A saída estruturada do Claude exige `additionalProperties: false` em todo
    objeto. Propriedades fora de `required` continuam opcionais."""
    if isinstance(node, list):
        return [to_json_schema(item) for item in node]
    if not isinstance(node, dict):
        return node
    out = {}
    for key, value in node.items():
        if key == "type" and isinstance(value, str):
            out[key] = value.lower()
        elif key == "properties":
            out[key] = {name: to_json_schema(sub) for name, sub in value.items()}
        else:
            out[key] = to_json_schema(value)
    if out.get("type") == "object":
        out.setdefault("additionalProperties", False)
    return out


def _messages(contents: list[dict]) -> list[dict]:
    """`contents` do Gemini ({"role": "model"|"user", "parts": [{"text"}]}) em
    mensagens do Claude. Partes vazias saem (o Claude recusa texto vazio)."""
    messages = []
    for item in contents:
        text = "\n".join(
            str(part["text"]) for part in item.get("parts", []) if str(part.get("text", "")).strip()
        )
        if not text:
            continue
        messages.append({"role": "assistant" if item.get("role") == "model" else "user", "content": text})
    if not messages or messages[0]["role"] != "user":
        raise AIError("Conversa sem mensagem da pessoa para enviar ao Claude")
    return messages


def generate(
    contents: list[dict], schema: dict | None, system_instruction: str | None = None,
    timeout: float = 60.0, allow_empty: bool = False,
) -> str:
    """Chamada ao Claude; devolve o texto da resposta (JSON, se houver schema).

    Não manda `temperature`: o Haiku 5.5 recusa valor diferente do padrão. A
    consistência vem do schema e das regras do prompt."""
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise AIError("Claude não configurado: defina ANTHROPIC_API_KEY em nootr/.env")

    request: dict = {
        "model": settings.claude_model,
        "max_tokens": _MAX_TOKENS,
        "messages": _messages(contents),
        "output_config": {"effort": settings.claude_effort},
    }
    if schema is not None:
        request["output_config"]["format"] = {"type": "json_schema", "schema": to_json_schema(schema)}
    if system_instruction:
        block: dict = {"type": "text", "text": system_instruction}
        if len(system_instruction) >= _CACHE_MIN_SYSTEM_CHARS:
            block["cache_control"] = {"type": "ephemeral"}
        request["system"] = [block]

    client = _get_client(settings.anthropic_api_key).with_options(timeout=timeout)
    try:
        response = client.messages.create(**request)
    except (anthropic.APITimeoutError, anthropic.APIConnectionError) as exc:
        raise AIError(f"Falha de rede ao chamar o Claude: {exc}") from exc
    except anthropic.APIStatusError as exc:
        raise AIError(f"Claude {exc.status_code}: {str(exc)[:300]}") from exc

    usage = response.usage
    # Para medir o custo de verdade: soma isso por dia e compare com a fatura.
    logger.info(
        "claude model=%s in=%s out=%s cache_read=%s cache_write=%s stop=%s",
        settings.claude_model, usage.input_tokens, usage.output_tokens,
        getattr(usage, "cache_read_input_tokens", 0), getattr(usage, "cache_creation_input_tokens", 0),
        response.stop_reason,
    )
    if response.stop_reason == "refusal":
        raise AIError("O Claude recusou o pedido (stop_reason=refusal)")
    if response.stop_reason == "max_tokens":
        raise AIError("Resposta do Claude cortada no limite de tokens")
    text = "".join(block.text for block in response.content if block.type == "text")
    if not text.strip() and not allow_empty:
        raise AIError("Resposta vazia do Claude")
    return text
