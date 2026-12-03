import pytest
from langchain_core.messages import HumanMessage
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from src.config import Settings
from src.integrations.bedrock import BedrockIntegration, EmbeddingError
from src.services.chat_graph import build_chat_graph
from src.utils.exceptions import ConfigurationError


def test_chat_model_uses_mantle_endpoint_and_key():
    settings = Settings(
        _env_file=None,
        aws_region="us-west-2",
        aws_bearer_token_bedrock="test-token",
        bedrock_mantle_model="test-chat-model",
    )

    model = BedrockIntegration(settings).chat_model()

    assert model.model_name == "test-chat-model"
    assert model.openai_api_base == (
        "https://bedrock-mantle.us-west-2.api.aws/v1"
    )


def test_chat_model_requires_mantle_key():
    integration = BedrockIntegration(Settings(_env_file=None))

    with pytest.raises(ConfigurationError, match="AWS_BEARER_TOKEN_BEDROCK"):
        integration.chat_model()


def test_langgraph_chat_flow_uses_langchain_model():
    graph = build_chat_graph(FakeListChatModel(responses=["Hello there"]))

    result = graph.invoke({"messages": [HumanMessage(content="Hi")]})

    assert result["messages"][-1].content == "Hello there"


def test_embedding_uses_langchain_bedrock_adapter(monkeypatch):
    calls = {}

    class FakeEmbeddings:
        def __init__(self, **kwargs):
            calls.update(kwargs)

        def embed_query(self, text: str) -> list[float]:
            calls["text"] = text
            return [0.25] * 4

    monkeypatch.setattr("src.integrations.bedrock.BedrockEmbeddings", FakeEmbeddings)
    settings = Settings(
        _env_file=None,
        aws_region="us-east-1",
        bedrock_embedding_model_id="amazon.titan-embed-text-v2:0",
        bedrock_embedding_dimensions=4,
    )

    result = BedrockIntegration(settings).embedding("support question")

    assert len(result) == 4
    assert calls["model_id"] == "amazon.titan-embed-text-v2:0"
    assert calls["region_name"] == "us-east-1"
    assert calls["model_kwargs"] == {"dimensions": 4, "normalize": True}
    assert calls["text"] == "support question"


def test_embedding_rejects_unexpected_dimensions(monkeypatch):
    class FakeEmbeddings:
        def __init__(self, **kwargs):
            calls.update(kwargs)

        def embed_query(self, text: str) -> list[float]:
            calls["text"] = text
            return [0.25] * 3

    calls = {}
    monkeypatch.setattr("src.integrations.bedrock.BedrockEmbeddings", FakeEmbeddings)
    integration = BedrockIntegration(
        Settings(_env_file=None, bedrock_embedding_dimensions=4)
    )

    with pytest.raises(EmbeddingError, match="expected 4, got 3"):
        integration.embedding("support question")
