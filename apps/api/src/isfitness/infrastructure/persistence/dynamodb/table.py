from __future__ import annotations

import copy
import time
from typing import Any, Protocol


class ConditionalCheckFailedError(Exception):
    pass


class DynamoTableProtocol(Protocol):
    async def get_item(self, pk: str, sk: str) -> dict[str, Any] | None: ...

    async def put_item(
        self, item: dict[str, Any], *, condition_not_exists: bool = False
    ) -> None: ...

    async def update_item(
        self,
        pk: str,
        sk: str,
        *,
        set_values: dict[str, Any] | None = None,
        add_values: dict[str, int] | None = None,
    ) -> dict[str, Any] | None: ...

    async def delete_item(
        self, pk: str, sk: str, *, condition_exists: bool = False
    ) -> bool: ...

    async def query(
        self,
        pk: str,
        *,
        sk_prefix: str | None = None,
        index_name: str | None = None,
        limit: int = 50,
        scan_forward: bool = False,
        exclusive_start_sk: str | None = None,
    ) -> list[dict[str, Any]]: ...

    async def batch_get_item(self, keys: list[tuple[str, str]]) -> list[dict[str, Any]]: ...

    async def transact_put_unique(self, items: list[dict[str, Any]]) -> None: ...


_GSI_KEYS = {
    "GSI1": ("GSI1PK", "GSI1SK"),
    "GSI2": ("GSI2PK", "GSI2SK"),
    "GSI3": ("GSI3PK", "GSI3SK"),
    "GSI4": ("GSI4PK", "GSI4SK"),
}


class InMemoryDynamoTable:
    def __init__(self, clock: Any = time.time) -> None:
        self._items: dict[tuple[str, str], dict[str, Any]] = {}
        self._clock = clock

    def _is_expired(self, item: dict[str, Any]) -> bool:
        ttl = item.get("ttl")
        return ttl is not None and float(ttl) <= float(self._clock())

    async def get_item(self, pk: str, sk: str) -> dict[str, Any] | None:
        item = self._items.get((pk, sk))
        if item is None:
            return None
        if self._is_expired(item):
            del self._items[(pk, sk)]
            return None
        return copy.deepcopy(item)

    async def put_item(
        self, item: dict[str, Any], *, condition_not_exists: bool = False
    ) -> None:
        key = (str(item["PK"]), str(item["SK"]))
        existing = self._items.get(key)
        if existing is not None and self._is_expired(existing):
            del self._items[key]
            existing = None
        if condition_not_exists and existing is not None:
            raise ConditionalCheckFailedError(f"Item already exists: {key}")
        self._items[key] = copy.deepcopy(item)

    async def update_item(
        self,
        pk: str,
        sk: str,
        *,
        set_values: dict[str, Any] | None = None,
        add_values: dict[str, int] | None = None,
    ) -> dict[str, Any] | None:
        key = (pk, sk)
        item = self._items.get(key)
        if item is None or self._is_expired(item):
            if set_values is None and add_values is not None:
                item = {"PK": pk, "SK": sk}
                self._items[key] = item
            else:
                return None
        if set_values:
            for field, value in set_values.items():
                item[field] = copy.deepcopy(value)
        if add_values:
            for field, delta in add_values.items():
                item[field] = int(item.get(field, 0)) + int(delta)
        return copy.deepcopy(item)

    async def delete_item(
        self, pk: str, sk: str, *, condition_exists: bool = False
    ) -> bool:
        key = (pk, sk)
        item = self._items.get(key)
        if item is None or self._is_expired(item):
            if condition_exists:
                raise ConditionalCheckFailedError(f"Item not found: {key}")
            return False
        del self._items[key]
        return True

    async def query(
        self,
        pk: str,
        *,
        sk_prefix: str | None = None,
        index_name: str | None = None,
        limit: int = 50,
        scan_forward: bool = False,
        exclusive_start_sk: str | None = None,
    ) -> list[dict[str, Any]]:
        if index_name is None:
            pk_attr, sk_attr = "PK", "SK"
        else:
            pk_attr, sk_attr = _GSI_KEYS[index_name]
        matched: list[dict[str, Any]] = []
        expired_keys: list[tuple[str, str]] = []
        for key, item in self._items.items():
            if self._is_expired(item):
                expired_keys.append(key)
                continue
            if item.get(pk_attr) != pk:
                continue
            sk_val = str(item.get(sk_attr, ""))
            if sk_prefix is not None and not sk_val.startswith(sk_prefix):
                continue
            if exclusive_start_sk is not None:
                if scan_forward and sk_val <= exclusive_start_sk:
                    continue
                if not scan_forward and sk_val >= exclusive_start_sk:
                    continue
            matched.append(item)
        for key in expired_keys:
            self._items.pop(key, None)
        matched.sort(key=lambda x: str(x.get(sk_attr, "")), reverse=not scan_forward)
        return [copy.deepcopy(x) for x in matched[:limit]]

    async def batch_get_item(self, keys: list[tuple[str, str]]) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for pk, sk in keys:
            item = await self.get_item(pk, sk)
            if item is not None:
                results.append(item)
        return results

    async def transact_put_unique(self, items: list[dict[str, Any]]) -> None:
        for item in items:
            key = (str(item["PK"]), str(item["SK"]))
            existing = self._items.get(key)
            if existing is not None and not self._is_expired(existing):
                raise ConditionalCheckFailedError(f"Item already exists: {key}")
        for item in items:
            key = (str(item["PK"]), str(item["SK"]))
            self._items[key] = copy.deepcopy(item)


class Boto3DynamoTable:
    def __init__(
        self,
        table_name: str,
        *,
        region_name: str = "us-east-1",
        endpoint_url: str | None = None,
    ) -> None:
        import boto3

        kwargs: dict[str, Any] = {"region_name": region_name}
        if endpoint_url:
            kwargs["endpoint_url"] = endpoint_url
        self._resource = boto3.resource("dynamodb", **kwargs)
        self._table = self._resource.Table(table_name)
        self._client = self._resource.meta.client
        self._table_name = table_name

    async def get_item(self, pk: str, sk: str) -> dict[str, Any] | None:
        import asyncio

        resp = await asyncio.to_thread(
            self._table.get_item, Key={"PK": pk, "SK": sk}
        )
        return resp.get("Item")

    async def put_item(
        self, item: dict[str, Any], *, condition_not_exists: bool = False
    ) -> None:
        import asyncio
        from botocore.exceptions import ClientError

        kwargs: dict[str, Any] = {"Item": item}
        if condition_not_exists:
            kwargs["ConditionExpression"] = "attribute_not_exists(PK) AND attribute_not_exists(SK)"
        try:
            await asyncio.to_thread(self._table.put_item, **kwargs)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                raise ConditionalCheckFailedError(str(exc)) from exc
            raise

    async def update_item(
        self,
        pk: str,
        sk: str,
        *,
        set_values: dict[str, Any] | None = None,
        add_values: dict[str, int] | None = None,
    ) -> dict[str, Any] | None:
        import asyncio

        parts: list[str] = []
        names: dict[str, str] = {}
        values: dict[str, Any] = {}
        idx = 0
        if set_values:
            assignments: list[str] = []
            for field, val in set_values.items():
                nk, vk = f"#n{idx}", f":v{idx}"
                names[nk] = field
                values[vk] = val
                assignments.append(f"{nk} = {vk}")
                idx += 1
            parts.append("SET " + ", ".join(assignments))
        if add_values:
            additions: list[str] = []
            for field, delta in add_values.items():
                nk, vk = f"#n{idx}", f":v{idx}"
                names[nk] = field
                values[vk] = int(delta)
                additions.append(f"{nk} {vk}")
                idx += 1
            parts.append("ADD " + ", ".join(additions))
        if not parts:
            return await self.get_item(pk, sk)
        resp = await asyncio.to_thread(
            self._table.update_item,
            Key={"PK": pk, "SK": sk},
            UpdateExpression=" ".join(parts),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
        return resp.get("Attributes")

    async def delete_item(
        self, pk: str, sk: str, *, condition_exists: bool = False
    ) -> bool:
        import asyncio
        from botocore.exceptions import ClientError

        kwargs: dict[str, Any] = {"Key": {"PK": pk, "SK": sk}}
        if condition_exists:
            kwargs["ConditionExpression"] = "attribute_exists(PK) AND attribute_exists(SK)"
        try:
            await asyncio.to_thread(self._table.delete_item, **kwargs)
            return True
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise

    async def query(
        self,
        pk: str,
        *,
        sk_prefix: str | None = None,
        index_name: str | None = None,
        limit: int = 50,
        scan_forward: bool = False,
        exclusive_start_sk: str | None = None,
    ) -> list[dict[str, Any]]:
        import asyncio
        from boto3.dynamodb.conditions import Key

        pk_attr, sk_attr = ("PK", "SK") if index_name is None else _GSI_KEYS[index_name]
        cond = Key(pk_attr).eq(pk)
        if sk_prefix is not None:
            cond = cond & Key(sk_attr).begins_with(sk_prefix)
        elif exclusive_start_sk is not None:
            cond = cond & (
                Key(sk_attr).gt(exclusive_start_sk)
                if scan_forward
                else Key(sk_attr).lt(exclusive_start_sk)
            )
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": cond,
            "ScanIndexForward": scan_forward,
            "Limit": limit,
        }
        if index_name is not None:
            kwargs["IndexName"] = index_name
        resp = await asyncio.to_thread(self._table.query, **kwargs)
        return list(resp.get("Items", ()))

    async def batch_get_item(self, keys: list[tuple[str, str]]) -> list[dict[str, Any]]:
        import asyncio

        if not keys:
            return []
        resp = await asyncio.to_thread(
            self._resource.batch_get_item,
            RequestItems={
                self._table_name: {
                    "Keys": [{"PK": pk, "SK": sk} for pk, sk in keys]
                }
            },
        )
        return list(resp.get("Responses", {}).get(self._table_name, ()))

    async def transact_put_unique(self, items: list[dict[str, Any]]) -> None:
        import asyncio
        from boto3.dynamodb.types import TypeSerializer
        from botocore.exceptions import ClientError

        serializer = TypeSerializer()
        transact_items = [
            {
                "Put": {
                    "TableName": self._table_name,
                    "Item": {k: serializer.serialize(v) for k, v in item.items()},
                    "ConditionExpression": "attribute_not_exists(PK) AND attribute_not_exists(SK)",
                }
            }
            for item in items
        ]
        try:
            await asyncio.to_thread(
                self._client.transact_write_items,
                TransactItems=transact_items,
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "TransactionCanceledException":
                raise ConditionalCheckFailedError(str(exc)) from exc
            raise
