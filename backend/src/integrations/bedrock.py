import json

import boto3
from botocore.config import Config
from openai import OpenAI


class BedrockIntegration:
    def __init__(self, settings):
        self.settings = settings
        self.runtime = boto3.client(
            "bedrock-runtime",
            region_name=settings.aws_region,
            config=Config(read_timeout=3600),
        )

    def embedding(self, text: str) -> list[float]:
        body = json.dumps({
            "inputText": text,
            "dimensions": self.settings.bedrock_embedding_dimensions,
            "normalize": True,
        })
        response = self.runtime.invoke_model(
            modelId=self.settings.bedrock_embedding_model_id,
            body=body,
            accept="application/json",
            contentType="application/json",
        )
        payload = json.loads(response["body"].read())
        embedding = payload["embedding"]
        if len(embedding) != self.settings.bedrock_embedding_dimensions:
            raise RuntimeError("Bedrock returned an unexpected embedding dimension")
        return embedding

    def mantle_client(self) -> OpenAI:
        return OpenAI(
            api_key=self.settings.aws_bearer_token_bedrock,
            base_url=f"https://bedrock-mantle.{self.settings.aws_region}.api.aws/v1",
        )
