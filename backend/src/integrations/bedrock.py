from functools import cached_property

from langchain_aws import BedrockEmbeddings
from langchain_openai import ChatOpenAI

from ..config import Settings
from ..utils.exceptions import ConfigurationError


class BedrockIntegration:
    def __init__(self, settings: Settings):
        self.settings = settings

    def embedding(self, text: str) -> list[float]:
        embedding = self.embedding_model.embed_query(text)
        if len(embedding) != self.settings.bedrock_embedding_dimensions:
            raise EmbeddingError(
                "Bedrock returned an unexpected embedding dimension: "
                f"expected {self.settings.bedrock_embedding_dimensions}, got {len(embedding)}"
            )
        return embedding

    def chat_model(self) -> ChatOpenAI:
        if not self.settings.aws_bearer_token_bedrock:
            raise ConfigurationError(
                "AWS_BEARER_TOKEN_BEDROCK is required for Bedrock Mantle chat"
            )
        return ChatOpenAI(
            model=self.settings.bedrock_mantle_model,
            api_key=self.settings.aws_bearer_token_bedrock,
            base_url=f"https://bedrock-mantle.{self.settings.aws_region}.api.aws/v1",
        )

    @cached_property
    def embedding_model(self) -> BedrockEmbeddings:
        return BedrockEmbeddings(
            model_id=self.settings.bedrock_embedding_model_id,
            region_name=self.settings.aws_region,
            model_kwargs={
                "dimensions": self.settings.bedrock_embedding_dimensions,
                "normalize": True,
            },
        )


class EmbeddingError(RuntimeError):
    """Raised when Bedrock returns an embedding with an unexpected shape."""
