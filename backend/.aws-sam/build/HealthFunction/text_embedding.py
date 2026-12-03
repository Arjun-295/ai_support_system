import json
import logging
import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from dotenv import load_dotenv


class EmbeddingError(Exception):
    """Raised when Bedrock returns an embedding error."""


logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def generate_embedding(model_id, body, region):
    """Generate an embedding with Amazon Titan Text Embeddings V2."""
    logger.info("Generating an embedding with model %s", model_id)

    bedrock = boto3.client(
        service_name="bedrock-runtime",
        region_name=region,
        config=Config(read_timeout=3600),
    )
    response = bedrock.invoke_model(
        body=body,
        modelId=model_id,
        accept="application/json",
        contentType="application/json",
    )
    response_body = json.loads(response["body"].read())

    error = response_body.get("error")
    if error is not None:
        raise EmbeddingError(f"Embedding generation error: {error}")

    logger.info("Successfully generated an embedding with model %s", model_id)
    return response_body


def main():
    load_dotenv()
    region = os.getenv("AWS_REGION", "us-east-1")
    model_id = "amazon.titan-embed-text-v2:0"
    input_text = "A short test sentence for text embeddings."
    dimensions = 1024

    request_body = json.dumps({
        "inputText": input_text,
        "dimensions": dimensions,
        "normalize": True,
    })

    try:
        response_body = generate_embedding(model_id, request_body, region)
    except ClientError as err:
        message = err.response["Error"]["Message"]
        logger.error("A Bedrock client error occurred: %s", message)
        raise

    embedding = response_body["embedding"]
    if len(embedding) != dimensions:
        raise EmbeddingError(
            f"Expected {dimensions} embedding values, got {len(embedding)}"
        )

    print(f"Input text: {input_text}")
    print(f"Input token count: {response_body['inputTextTokenCount']}")
    print(f"Embedding dimensions: {len(embedding)}")


if __name__ == "__main__":
    main()
