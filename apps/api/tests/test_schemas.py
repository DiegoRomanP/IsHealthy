"""Schemas de presentación: email normalizado, límite bcrypt y whitespace."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from isfitness.presentation.schemas.auth import LoginRequest, RegisterRequest
from isfitness.presentation.schemas.comments import CreateCommentRequest
from isfitness.presentation.schemas.posts import CreatePostRequest


def test_register_request_normaliza_email():
    payload = RegisterRequest(
        email="  ANA@Ejemplo.COM ", password="S3creta!2026", username="ana_fit"
    )
    assert payload.email == "ana@ejemplo.com"


def test_login_request_normaliza_email():
    payload = LoginRequest(email=" ANA@Ejemplo.COM ", password="S3creta!2026")
    assert payload.email == "ana@ejemplo.com"


@pytest.mark.parametrize(
    "password",
    ["a" * 73, "ñ" * 37],  # 73 bytes ASCII / 74 bytes UTF-8
)
def test_password_mas_de_72_bytes_rechazada(password):
    with pytest.raises(ValidationError):
        RegisterRequest(
            email="ana@ejemplo.com", password=password, username="ana_fit"
        )
    with pytest.raises(ValidationError):
        LoginRequest(email="ana@ejemplo.com", password=password)


def test_password_exactamente_72_bytes_aceptada():
    password = "a" * 72
    assert RegisterRequest(
        email="ana@ejemplo.com", password=password, username="ana_fit"
    ).password == password
    assert LoginRequest(email="ana@ejemplo.com", password=password).password == password


def test_create_post_strip_content():
    payload = CreatePostRequest(content="  mi comida  ")
    assert payload.content == "mi comida"


@pytest.mark.parametrize("content", ["   ", "\t\n", ""])
def test_create_post_rechaza_content_vacio(content):
    with pytest.raises(ValidationError):
        CreatePostRequest(content=content, image_id="img_123")


def test_create_post_sin_campos_rechazado():
    with pytest.raises(ValidationError):
        CreatePostRequest()


def test_create_comment_strip_content():
    payload = CreateCommentRequest(content="  rico  ")
    assert payload.content == "rico"


@pytest.mark.parametrize("content", ["   ", "\n\t", ""])
def test_create_comment_rechaza_content_vacio(content):
    with pytest.raises(ValidationError):
        CreateCommentRequest(content=content)
