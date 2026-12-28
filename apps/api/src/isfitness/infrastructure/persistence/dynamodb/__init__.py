from __future__ import annotations

from isfitness.infrastructure.persistence.dynamodb.repositories import (
    DynamoAnalysisJobRepository,
    DynamoCommentRepository,
    DynamoLikeRepository,
    DynamoPostRepository,
    DynamoProductRepository,
    DynamoProductVerificationRepository,
    DynamoUserRepository,
)
from isfitness.infrastructure.persistence.dynamodb.stores import (
    DynamoAnalysisCache,
    DynamoIdempotencyStore,
    DynamoMediaRegistry,
    DynamoRateLimitStore,
)
from isfitness.infrastructure.persistence.dynamodb.table import (
    Boto3DynamoTable,
    DynamoTableProtocol,
    InMemoryDynamoTable,
)

__all__ = [
    "Boto3DynamoTable",
    "DynamoAnalysisCache",
    "DynamoAnalysisJobRepository",
    "DynamoCommentRepository",
    "DynamoIdempotencyStore",
    "DynamoLikeRepository",
    "DynamoMediaRegistry",
    "DynamoPostRepository",
    "DynamoProductRepository",
    "DynamoProductVerificationRepository",
    "DynamoRateLimitStore",
    "DynamoTableProtocol",
    "DynamoUserRepository",
    "InMemoryDynamoTable",
]
