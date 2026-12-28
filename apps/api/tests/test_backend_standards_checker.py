from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import check_backend_standards as checker


def _write(base: Path, rel: str, content: str) -> None:
    target = base / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def test_checker_catches_all_critical_violations(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "apps/api/src/isfitness/presentation/dependencies.py",
        "def get_db():\n    return None\n",
    )
    _write(
        tmp_path,
        "apps/api/src/isfitness/main.py",
        "app = None\n",
    )
    _write(
        tmp_path,
        "apps/api/src/isfitness/infrastructure/storage/s3_presigned_storage.py",
        "class S3PresignedStorage:\n"
        "    async def f(self):\n"
        "        try:\n"
        "            return True\n"
        "        except Exception:\n"
        "            return False\n",
    )
    _write(
        tmp_path,
        "apps/api/src/isfitness/infrastructure/persistence/dynamodb/table.py",
        "class Boto3DynamoTable:\n"
        "    async def get_item(self, pk, sk):\n"
        "        return {'PK': pk}\n"
        "    async def batch_get_item(self, keys):\n"
        "        return []\n"
        "    async def query(self, pk, sk_prefix=None, exclusive_start_sk=None):\n"
        "        if sk_prefix is not None:\n"
        "            return []\n"
        "        elif exclusive_start_sk is not None:\n"
        "            return []\n"
        "        return []\n",
    )
    _write(
        tmp_path,
        "apps/api/src/isfitness/infrastructure/persistence/dynamodb/repositories.py",
        "class DynamoProductRepository:\n"
        "    async def add(self, tokens):\n"
        "        for tok in tokens:\n"
        "            await self._table.put_item({'PK': tok})\n",
    )
    _write(
        tmp_path,
        "apps/media-processor/handler.py",
        "from PIL import Image\n"
        "def handler(event, context):\n"
        "    Image.open(None)\n",
    )
    _write(
        tmp_path,
        "apps/ocr-worker/src/ocr_worker/sqs_handler.py",
        "def bad_handler(event, processor):\n"
        "    return processor(event)\n",
    )
    _write(
        tmp_path,
        "apps/ocr-worker/src/ocr_worker/pipeline.py",
        "class FreeOcrPipeline:\n"
        "    async def process(self, image):\n"
        "        return self._ocr_engine.extract_lines(image)\n",
    )
    _write(
        tmp_path,
        "apps/mobile/src/services/api.ts",
        "export async function load() { return fetch('/api/v1/feed'); }\n",
    )
    _write(
        tmp_path,
        "infra/aws/template.yaml",
        "AWSTemplateFormatVersion: '2010-09-09'\n"
        "Parameters:\n"
        "  AlertEmail:\n"
        "    Type: String\n"
        "    Default: alerts@example.com\n"
        "Resources:\n"
        "  Table:\n"
        "    Type: AWS::DynamoDB::Table\n"
        "    Properties:\n"
        "      BillingMode: PROVISIONED\n"
        "      ProvisionedThroughput:\n"
        "        ReadCapacityUnits: 25\n"
        "        WriteCapacityUnits: 25\n"
        "      GlobalSecondaryIndexes:\n"
        "        - IndexName: GSI1\n"
        "          ProvisionedThroughput:\n"
        "            ReadCapacityUnits: 10\n"
        "            WriteCapacityUnits: 10\n"
        "  MediaBucket:\n"
        "    Type: AWS::S3::Bucket\n"
        "    Properties:\n"
        "      PublicAccessBlockConfiguration:\n"
        "        BlockPublicPolicy: true\n"
        "      CorsConfiguration:\n"
        "        CorsRules:\n"
        "          - AllowedOrigins: ['*']\n"
        "  ApiFunction:\n"
        "    Type: AWS::Serverless::Function\n"
        "    Properties:\n"
        "      CodeUri: ../../apps/ocr-worker/\n"
        "      Handler: ocr_worker.sqs_handler.bad_handler\n"
        "      MemorySize: 256\n"
        "  Budget:\n"
        "    Type: AWS::Budgets::Budget\n"
        "    Properties: {}\n",
    )
    _write(
        tmp_path,
        ".plans/architecture/sample.md",
        "# Plan\n- **Estado:** `terminado`\n\n## 4. Archivos\n| Comp | Archivos | Accion |\n|---|---|---|\n| X | `apps/api/missing_file.py` | Crear |\n",
    )

    violations = checker.run_backend_rules(tmp_path, diff_base=None)
    rules = {v.rule for v in violations}
    assert "no-unwired-adapters" in rules
    assert "no-blocking-sync-in-async" in rules
    assert "dynamodb-free-tier-budget" in rules
    assert "sam-handler-signature" in rules
    assert "sam-cloudfront-required" in rules
    assert "sam-security-and-cost-guards" in rules
    assert "dynamodb-ttl-read-filter" in rules
    assert "dynamodb-batch-resilience" in rules
    assert "dynamodb-query-cursor-prefix" in rules
    assert "dynamodb-unbounded-loop-writes" in rules
    assert "no-silent-exception-swallow" in rules
    assert "pil-decompression-bomb-guard" in rules
    assert "client-network-resilience" in rules
    assert "plan-integrity-gate" in rules


def test_checker_passes_clean_architecture(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "apps/api/src/isfitness/presentation/dependencies.py",
        "from isfitness.infrastructure.storage.s3_presigned_storage import S3PresignedStorage\n"
        "from isfitness.infrastructure.persistence.dynamodb.repositories import DynamoProductRepository\n",
    )
    _write(
        tmp_path,
        "apps/api/src/isfitness/main.py",
        "app = None\n",
    )
    _write(
        tmp_path,
        "apps/api/src/isfitness/infrastructure/storage/s3_presigned_storage.py",
        "import logging\n"
        "logger = logging.getLogger(__name__)\n"
        "class S3PresignedStorage:\n"
        "    async def f(self):\n"
        "        try:\n"
        "            return True\n"
        "        except Exception as exc:\n"
        "            logger.warning('%s', exc)\n"
        "            return False\n",
    )
    _write(
        tmp_path,
        "apps/api/src/isfitness/infrastructure/persistence/dynamodb/table.py",
        "import time\n"
        "class Boto3DynamoTable:\n"
        "    async def get_item(self, pk, sk):\n"
        "        item = {'PK': pk, 'ttl': 9999999999}\n"
        "        if item.get('ttl') and item['ttl'] <= time.time():\n"
        "            return None\n"
        "        return item\n"
        "    async def batch_get_item(self, keys):\n"
        "        chunk_size = 100\n"
        "        resp = {'UnprocessedKeys': {}}\n"
        "        return [keys[:chunk_size], resp]\n"
        "    async def query(self, pk, sk_prefix=None, exclusive_start_sk=None):\n"
        "        if sk_prefix is not None and exclusive_start_sk is not None:\n"
        "            return []\n"
        "        return []\n",
    )
    _write(
        tmp_path,
        "apps/api/src/isfitness/infrastructure/persistence/dynamodb/repositories.py",
        "class DynamoProductRepository:\n"
        "    async def add(self, tokens):\n"
        "        await self._table.batch_write_items(tokens)\n",
    )
    _write(
        tmp_path,
        "apps/media-processor/handler.py",
        "from PIL import Image\n"
        "Image.MAX_IMAGE_PIXELS = 16000000\n"
        "def handler(event, context):\n"
        "    Image.open(None)\n",
    )
    _write(
        tmp_path,
        "apps/mobile/src/services/api.ts",
        "export async function load() {\n"
        "  const c = new AbortController();\n"
        "  return fetch('/api/v1/posts', { signal: c.signal, headers: { 'Idempotency-Key': 'k' } });\n"
        "}\n",
    )
    _write(
        tmp_path,
        "infra/aws/template.yaml",
        "AWSTemplateFormatVersion: '2010-09-09'\n"
        "Parameters:\n"
        "  AlertEmail:\n"
        "    Type: String\n"
        "Resources:\n"
        "  Table:\n"
        "    Type: AWS::DynamoDB::Table\n"
        "    Properties:\n"
        "      BillingMode: PROVISIONED\n"
        "      ProvisionedThroughput:\n"
        "        ReadCapacityUnits: 10\n"
        "        WriteCapacityUnits: 10\n"
        "      GlobalSecondaryIndexes:\n"
        "        - IndexName: GSI1\n"
        "          ProvisionedThroughput:\n"
        "            ReadCapacityUnits: 7\n"
        "            WriteCapacityUnits: 7\n"
        "        - IndexName: GSI2\n"
        "          ProvisionedThroughput:\n"
        "            ReadCapacityUnits: 4\n"
        "            WriteCapacityUnits: 4\n"
        "        - IndexName: GSI3\n"
        "          ProvisionedThroughput:\n"
        "            ReadCapacityUnits: 4\n"
        "            WriteCapacityUnits: 4\n"
        "  MediaBucket:\n"
        "    Type: AWS::S3::Bucket\n"
        "    Properties:\n"
        "      PublicAccessBlockConfiguration:\n"
        "        BlockPublicPolicy: true\n"
        "      CorsConfiguration:\n"
        "        CorsRules:\n"
        "          - AllowedOrigins: ['https://app.isfitness.pe']\n"
        "  MediaDistribution:\n"
        "    Type: AWS::CloudFront::Distribution\n"
        "    Properties: {}\n"
        "  ApiFunctionLogGroup:\n"
        "    Type: AWS::Logs::LogGroup\n"
        "    Properties:\n"
        "      LogGroupName: /aws/lambda/ApiFunction\n"
        "      RetentionInDays: 14\n"
        "  ApiFunction:\n"
        "    Type: AWS::Serverless::Function\n"
        "    Properties:\n"
        "      CodeUri: ../../apps/media-processor/\n"
        "      Handler: handler.handler\n"
        "      MemorySize: 512\n"
        "      Policies:\n"
        "        - S3CrudPolicy:\n"
        "            BucketName: media\n"
        "  Budget:\n"
        "    Type: AWS::Budgets::Budget\n"
        "    Properties: {}\n",
    )

    assert checker.run_backend_rules(tmp_path, diff_base=None) == []
