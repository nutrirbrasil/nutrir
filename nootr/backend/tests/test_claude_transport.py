"""Transporte do Claude (services/ai/claude.py): conversão do pedido no formato
do Gemini, schemas, erros, e a regra de que o áudio nunca vai pro Claude."""
import anthropic
import httpx
import pytest

from backend.app.services.ai import AIError, claude, gemini


class _Settings:
    ia_provider = "claude"
    anthropic_api_key = "sk-ant-fake"
    claude_model = "claude-haiku-5-5"
    claude_effort = "medium"
    gemini_api_key = "fake-key"
    gemini_model = "gemini-fake"


class _Usage:
    input_tokens = 10
    output_tokens = 5
    cache_read_input_tokens = 0
    cache_creation_input_tokens = 0


class _Block:
    type = "text"

    def __init__(self, text):
        self.text = text


class _Response:
    def __init__(self, text="ok", stop_reason="end_turn"):
        self.content = [_Block(text)]
        self.usage = _Usage()
        self.stop_reason = stop_reason


class _FakeClient:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.requests, self.options = result or _Response(), error, [], {}

    def with_options(self, **options):
        self.options = options
        return self

    @property
    def messages(self):
        return self

    def create(self, **request):
        self.requests.append(request)
        if self.error:
            raise self.error
        return self.result


@pytest.fixture
def fake(monkeypatch):
    client = _FakeClient()
    monkeypatch.setattr(claude, "get_settings", lambda: _Settings())
    monkeypatch.setattr(claude, "_get_client", lambda key: client)
    monkeypatch.setattr(gemini, "get_settings", lambda: _Settings())
    return client


def _status_error(status: int) -> anthropic.APIStatusError:
    response = httpx.Response(status, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    return anthropic.APIStatusError("falhou", response=response, body=None)


# ---------- schema ----------

def test_schema_vira_json_schema():
    out = claude.to_json_schema({
        "type": "ARRAY",
        "items": {
            "type": "OBJECT",
            "properties": {"name": {"type": "STRING"}, "kcal": {"type": "NUMBER"}, "ok": {"type": "BOOLEAN"}},
            "required": ["name"],
        },
    })
    assert out["type"] == "array"
    item = out["items"]
    assert item["type"] == "object"
    assert item["additionalProperties"] is False
    assert item["properties"]["kcal"]["type"] == "number"
    assert item["properties"]["ok"]["type"] == "boolean"
    # Propriedade fora de "required" continua opcional (ex: metas do documento).
    assert item["required"] == ["name"]


def test_todos_os_schemas_do_projeto_convertem_sem_sobra():
    schemas = {name: value for name, value in vars(gemini).items() if name.endswith("_SCHEMA") and isinstance(value, dict)}
    assert len(schemas) >= 8

    def check(node, where):
        if isinstance(node, dict):
            if "type" in node:
                assert node["type"] == node["type"].lower(), where
            if node.get("type") == "object":
                assert node.get("additionalProperties") is False, where
            for key, value in node.items():
                check(value, f"{where}.{key}")
        elif isinstance(node, list):
            for i, value in enumerate(node):
                check(value, f"{where}[{i}]")

    for name, schema in schemas.items():
        check(claude.to_json_schema(schema), name)


def test_conversao_nao_altera_o_schema_original():
    original = {"type": "OBJECT", "properties": {"a": {"type": "STRING"}}}
    claude.to_json_schema(original)
    assert original == {"type": "OBJECT", "properties": {"a": {"type": "STRING"}}}


# ---------- pedido ----------

def test_pedido_basico(fake):
    text = claude.generate(
        [{"role": "user", "parts": [{"text": "oi"}]}, {"role": "model", "parts": [{"text": "olá"}]},
         {"role": "user", "parts": [{"text": "comi pão"}]}],
        {"type": "OBJECT", "properties": {"reply": {"type": "STRING"}}, "required": ["reply"]},
        system_instruction="Você é o Noo.", timeout=42.0,
    )
    assert text == "ok"
    request = fake.requests[0]
    assert request["model"] == "claude-haiku-5-5"
    assert [m["role"] for m in request["messages"]] == ["user", "assistant", "user"]
    assert request["messages"][2]["content"] == "comi pão"
    assert request["output_config"]["effort"] == "medium"
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["output_config"]["format"]["schema"]["type"] == "object"
    # O Haiku 5.5 recusa temperature diferente do padrão: nunca é enviada.
    assert "temperature" not in request
    assert request["system"] == [{"type": "text", "text": "Você é o Noo."}]
    assert fake.options == {"timeout": 42.0}


def test_sem_schema_nao_pede_formato(fake):
    claude.generate([{"parts": [{"text": "explique"}]}], None)
    assert "format" not in fake.requests[0]["output_config"]


def test_prompt_de_sistema_grande_vai_para_o_cache(fake):
    claude.generate([{"parts": [{"text": "oi"}]}], None, system_instruction="x" * 9000)
    assert fake.requests[0]["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_partes_vazias_saem_e_conversa_sem_pessoa_falha(fake):
    claude.generate([{"parts": [{"text": "  "}, {"text": "oi"}]}], None)
    assert fake.requests[0]["messages"] == [{"role": "user", "content": "oi"}]
    with pytest.raises(AIError):
        claude.generate([{"role": "model", "parts": [{"text": "só eu falei"}]}], None)
    with pytest.raises(AIError):
        claude.generate([{"parts": [{"text": ""}]}], None)


def test_sem_chave_falha_claro(monkeypatch):
    class _Sem(_Settings):
        anthropic_api_key = ""

    monkeypatch.setattr(claude, "get_settings", lambda: _Sem())
    with pytest.raises(AIError, match="ANTHROPIC_API_KEY"):
        claude.generate([{"parts": [{"text": "oi"}]}], None)


# ---------- respostas e erros ----------

def test_recusa_e_corte_viram_erro(fake):
    fake.result = _Response("x", stop_reason="refusal")
    with pytest.raises(AIError, match="recusou"):
        claude.generate([{"parts": [{"text": "oi"}]}], None)
    fake.result = _Response("{", stop_reason="max_tokens")
    with pytest.raises(AIError, match="cortada"):
        claude.generate([{"parts": [{"text": "oi"}]}], None)


def test_resposta_vazia(fake):
    fake.result = _Response("   ")
    with pytest.raises(AIError, match="vazia"):
        claude.generate([{"parts": [{"text": "oi"}]}], None)
    assert claude.generate([{"parts": [{"text": "oi"}]}], None, allow_empty=True) == "   "


def test_erros_da_api_viram_aierror(fake):
    fake.error = _status_error(529)
    with pytest.raises(AIError, match="Claude 529"):
        claude.generate([{"parts": [{"text": "oi"}]}], None)
    fake.error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
    with pytest.raises(AIError, match="Falha de rede ao chamar o Claude"):
        claude.generate([{"parts": [{"text": "oi"}]}], None)


# ---------- roteamento: texto no Claude, áudio no Gemini ----------

def test_texto_vai_para_o_claude(fake, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("texto não pode ir pro Gemini"))
    assert gemini._generate("oi", None) == "ok"
    assert len(fake.requests) == 1


def test_audio_continua_no_gemini(fake, monkeypatch):
    chamadas = []

    class _Resposta:
        status_code = 200
        text = ""

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": " comi dois ovos "}]}}]}

    def _post(url, **kwargs):
        chamadas.append(url)
        return _Resposta()

    monkeypatch.setattr(httpx, "post", _post)
    assert gemini.transcribe_audio(b"\x00\x01", "audio/webm") == "comi dois ovos"
    assert len(chamadas) == 1 and "generativelanguage" in chamadas[0]
    assert fake.requests == []


def test_com_provider_gemini_nada_vai_pro_claude(fake, monkeypatch):
    class _Gemini(_Settings):
        ia_provider = "gemini"

    monkeypatch.setattr(gemini, "get_settings", lambda: _Gemini())

    class _Resposta:
        status_code = 200
        text = ""

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "do gemini"}]}}]}

    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resposta())
    assert gemini._generate("oi", None) == "do gemini"
    assert fake.requests == []
