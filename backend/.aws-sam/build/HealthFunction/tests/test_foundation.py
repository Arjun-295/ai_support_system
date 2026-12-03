from uuid import uuid4

from pydantic import ValidationError as PydanticValidationError

from src.config import Settings
from src.models.orm import Base
from src.models.schemas import DocumentCreate, TicketCreate, UserCreate
from src.utils.exceptions import NotFoundError
from src.utils.responses import error_response, success_response


def test_settings_resolve_database_url():
    settings = Settings(
        _env_file=None,
        postgres_host="db",
        postgres_port=5432,
        postgres_db="support",
        postgres_user="app",
        postgres_password="secret",
    )
    assert settings.resolved_database_url() == "postgresql+psycopg://app:secret@db:5432/support"


def test_pydantic_user_validation():
    user = UserCreate(email="customer@example.com", name="Customer")
    assert user.role == "CUSTOMER"
    try:
        UserCreate(email="not-an-email", name="Customer")
    except PydanticValidationError:
        pass
    else:
        raise AssertionError("invalid email was accepted")


def test_phase1_model_names_exist():
    assert set(Base.metadata.tables) == {
        "users",
        "conversations",
        "messages",
        "tickets",
        "documents",
    }


def test_ticket_and_document_validation():
    TicketCreate(
        customer_id=uuid4(),
        subject="Cannot pay",
        description="Payment is failing",
        category="PAYMENT",
        priority="HIGH",
    )
    DocumentCreate(
        file_name="guide.pdf",
        s3_key="documents/guide.pdf",
        file_type="PDF",
        uploaded_by=uuid4(),
    )


def test_response_envelopes():
    assert success_response({"ok": True}, status_code=201)["statusCode"] == 201
    error = error_response(NotFoundError("Ticket not found"))
    assert error["statusCode"] == 404
    assert error["body"]["error"]["code"] == "NOT_FOUND"
