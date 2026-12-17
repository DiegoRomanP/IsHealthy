"""Router auth: POST /auth/register · POST /auth/login · GET /auth/me."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status

from isfitness.application.dtos import AuthResult
from isfitness.application.use_cases.get_me import GetMe
from isfitness.application.use_cases.login_user import LoginUser
from isfitness.application.use_cases.register_user import RegisterUser
from isfitness.domain.entities.user import User
from isfitness.presentation.dependencies import (
    get_current_user,
    get_get_me,
    get_login_user,
    get_register_user,
)
from isfitness.presentation.schemas.auth import (
    AuthResponse,
    LoginRequest,
    MeResponse,
    RegisterRequest,
)
from isfitness.presentation.schemas.common import UserSchema

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_response(result: AuthResult) -> AuthResponse:
    return AuthResponse(
        user=UserSchema(
            id=result.user.id,
            email=result.user.email,
            username=result.user.username,
            created_at=result.user.created_at,
        ),
        token=result.token,
    )


@router.post(
    "/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED
)
async def register(
    payload: RegisterRequest,
    register_user: RegisterUser = Depends(get_register_user),
) -> AuthResponse:
    result = await register_user.execute(
        email=payload.email, password=payload.password, username=payload.username
    )
    return _auth_response(result)


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest, login_user: LoginUser = Depends(get_login_user)
) -> AuthResponse:
    result = await login_user.execute(email=payload.email, password=payload.password)
    return _auth_response(result)


@router.get("/me", response_model=MeResponse)
async def me(
    current_user: User = Depends(get_current_user),
    get_me: GetMe = Depends(get_get_me),
) -> MeResponse:
    user = await get_me.execute(current_user.id)
    return MeResponse(
        user=UserSchema(
            id=user.id,
            email=user.email,
            username=user.username,
            created_at=user.created_at,
        )
    )
