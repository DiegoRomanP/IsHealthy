from __future__ import annotations

import asyncio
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
        set_if_not_exists: dict[str, Any] | None = None,
        add_values: dict[str, int] | None = None,
        remove_attrs: list[str] | None = None,
        condition_exists: bool = False,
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

    async def batch_write_items(self, items: list[dict[str, Any]]) -> None: ...

    async def transact_put_unique(self, items: list[dict[str, Any]]) -> None: ...

    async def transact_write_items(self, operations: list[dict[str, Any]]) -> None: ...


_GSI_KEYS = {
    "GSI1": ("GSI1PK", "GSI1SK"),
    "GSI2": ("GSI2PK", "GSI2SK"),
    "GSI3": ("GSI3PK", "GSI3SK"),
    "GSI4": ("GSI4PK", "GSI4SK"),
}


def _build_update_expression(
    *,
    set_values: dict[str, Any] | None = None,
    set_if_not_exists: dict[str, Any] | None = None,
    add_values: dict[str, int] | None = None,
    remove_attrs: list[str] | None = None,
) -> tuple[str, dict[str, str], dict[str, Any]]:
    parts: list[str] = []
    names: dict[str, str] = {}
    values: dict[str, Any] = {}
    idx = 0

    set_clauses: list[str] = []
    if set_values:
        for field, val in set_values.items():
            nk, vk = f"#n{idx}", f":v{idx}"
            names[nk] = field
            values[vk] = val
            set_clauses.append(f"{nk} = {vk}")
            idx += 1
    if set_if_not_exists:
        for field, val in set_if_not_exists.items():
            nk, vk = f"#n{idx}", f":v{idx}"
            names[nk] = field
            values[vk] = val
            set_clauses.append(f"{nk} = if_not_exists({nk}, {vk})")
            idx += 1
    if set_clauses:
        parts.append("SET " + ", ".join(set_clauses))

    if add_values:
        add_clauses: list[str] = []
        for field, delta in add_values.items():
            nk, vk = f"#n{idx}", f":v{idx}"
            names[nk] = field
            values[vk] = int(delta)
            add_clauses.append(f"{nk} {vk}")
            idx += 1
        parts.append("ADD " + ", ".join(add_clauses))

    if remove_attrs:
        remove_clauses: list[str] = []
        for field in remove_attrs:
            nk = f"#n{idx}"
            names[nk] = field
            remove_clauses.append(nk)
            idx += 1
        parts.append("REMOVE " + ", ".join(remove_clauses))

    return " ".join(parts), names, values


class InMemoryDynamoTable:
    def __init__(self, clock: Any = time.time) -> None:
        self._items: dict[tuple[str, str], dict[str, Any]] = {}
        self._clock = clock

    def _is_expired(self, item: dict[str, Any]) -> bool:
        ttl = item.get("ttl")
        return ttl is not None and float(ttl) <= float(self._clock())

    def _apply_update(
        self,
        item: dict[str, Any],
        *,
        set_values: dict[str, Any] | None = None,
        set_if_not_exists: dict[str, Any] | None = None,
        add_values: dict[str, int] | None = None,
        remove_attrs: list[str] | None = None,
    ) -> None:
        if set_values:
            for field, value in set_values.items():
                item[field] = copy.deepcopy(value)
        if set_if_not_exists:
            for field, value in set_if_not_exists.items():
                if field not in item:
                    item[field] = copy.deepcopy(value)
        if add_values:
            for field, delta in add_values.items():
                item[field] = int(item.get(field, 0)) + int(delta)
        if remove_attrs:
            for field in remove_attrs:
                item.pop(field, None)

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
        set_if_not_exists: dict[str, Any] | None = None,
        add_values: dict[str, int] | None = None,
        remove_attrs: list[str] | None = None,
        condition_exists: bool = False,
    ) -> dict[str, Any] | None:
        key = (pk, sk)
        item = self._items.get(key)
        if item is None or self._is_expired(item):
            if condition_exists:
                raise ConditionalCheckFailedError(f"Item not found: {key}")
            if set_values is None and (add_values is not None or set_if_not_exists is not None):
                item = {"PK": pk, "SK": sk}
                self._items[key] = item
            else:
                return None
        self._apply_update(
            item,
            set_values=set_values,
            set_if_not_exists=set_if_not_exists,
            add_values=add_values,
            remove_attrs=remove_attrs,
        )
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
        for pk, sk in dict.fromkeys(keys):
            item = await self.get_item(pk, sk)
            if item is not None:
                results.append(item)
        return results

    async def batch_write_items(self, items: list[dict[str, Any]]) -> None:
        for item in items:
            key = (str(item["PK"]), str(item["SK"]))
            self._items[key] = copy.deepcopy(item)

    async def transact_put_unique(self, items: list[dict[str, Any]]) -> None:
        await self.transact_write_items(
            [{"action": "put", "item": item, "condition_not_exists": True} for item in items]
        )

    async def transact_write_items(self, operations: list[dict[str, Any]]) -> None:
        for op in operations:
            action = op["action"]
            if action == "put":
                item = op["item"]
                key = (str(item["PK"]), str(item["SK"]))
                existing = self._items.get(key)
                if op.get("condition_not_exists") and existing is not None and not self._is_expired(existing):
                    raise ConditionalCheckFailedError(f"Item already exists: {key}")
            elif action == "delete":
                key = (str(op["pk"]), str(op["sk"]))
                existing = self._items.get(key)
                if op.get("condition_exists") and (existing is None or self._is_expired(existing)):
                    raise ConditionalCheckFailedError(f"Item not found: {key}")
            elif action == "update":
                key = (str(op["pk"]), str(op["sk"]))
                existing = self._items.get(key)
                if op.get("condition_exists") and (existing is None or self._is_expired(existing)):
                    raise ConditionalCheckFailedError(f"Item not found: {key}")
            else:
                raise ValueError(f"Unsupported transaction action: {action}")

        for op in operations:
            action = op["action"]
            if action == "put":
                item = op["item"]
                key = (str(item["PK"]), str(item["SK"]))
                self._items[key] = copy.deepcopy(item)
            elif action == "delete":
                key = (str(op["pk"]), str(op["sk"]))
                self._items.pop(key, None)
            elif action == "update":
                pk = str(op["pk"])
                sk = str(op["sk"])
                key = (pk, sk)
                target = self._items.get(key)
                if target is None or self._is_expired(target):
                    target = {"PK": pk, "SK": sk}
                    self._items[key] = target
                self._apply_update(
                    target,
                    set_values=op.get("set_values"),
                    set_if_not_exists=op.get("set_if_not_exists"),
                    add_values=op.get("add_values"),
                    remove_attrs=op.get("remove_attrs"),
                )


class Boto3DynamoTable:
    def __init__(
        self,
        table_name: str,
        *,
        region_name: str = "us-east-1",
        endpoint_url: str | None = None,
        clock: Any = time.time,
    ) -> None:
        import boto3

        kwargs: dict[str, Any] = {"region_name": region_name}
        if endpoint_url:
            kwargs["endpoint_url"] = endpoint_url
        self._resource = boto3.resource("dynamodb", **kwargs)
        self._table = self._resource.Table(table_name)
        self._client = self._resource.meta.client
        self._table_name = table_name
        self._clock = clock

    def _is_expired(self, item: dict[str, Any]) -> bool:
        ttl = item.get("ttl")
        return ttl is not None and float(ttl) <= float(self._clock())

    async def get_item(self, pk: str, sk: str) -> dict[str, Any] | None:
        resp = await asyncio.to_thread(
            self._table.get_item, Key={"PK": pk, "SK": sk}
        )
        item = resp.get("Item")
        if item is None:
            return None
        ttl = item.get("ttl")
        if ttl is not None and float(ttl) <= float(self._clock()):
            return None
        return item

    async def put_item(
        self, item: dict[str, Any], *, condition_not_exists: bool = False
    ) -> None:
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
        set_if_not_exists: dict[str, Any] | None = None,
        add_values: dict[str, int] | None = None,
        remove_attrs: list[str] | None = None,
        condition_exists: bool = False,
    ) -> dict[str, Any] | None:
        from botocore.exceptions import ClientError

        expr, names, values = _build_update_expression(
            set_values=set_values,
            set_if_not_exists=set_if_not_exists,
            add_values=add_values,
            remove_attrs=remove_attrs,
        )
        if not expr:
            return await self.get_item(pk, sk)
        kwargs: dict[str, Any] = {
            "Key": {"PK": pk, "SK": sk},
            "UpdateExpression": expr,
            "ExpressionAttributeNames": names,
            "ReturnValues": "ALL_NEW",
        }
        if values:
            kwargs["ExpressionAttributeValues"] = values
        if condition_exists:
            kwargs["ConditionExpression"] = "attribute_exists(PK) AND attribute_exists(SK)"
        try:
            resp = await asyncio.to_thread(self._table.update_item, **kwargs)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                raise ConditionalCheckFailedError(str(exc)) from exc
            raise
        return resp.get("Attributes")

    async def delete_item(
        self, pk: str, sk: str, *, condition_exists: bool = False
    ) -> bool:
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
        from boto3.dynamodb.conditions import Key

        pk_attr, sk_attr = ("PK", "SK") if index_name is None else _GSI_KEYS[index_name]
        cond = Key(pk_attr).eq(pk)
        has_prefix = sk_prefix is not None
        has_cursor = exclusive_start_sk is not None
        query_limit = limit
        if has_prefix and has_cursor:
            assert sk_prefix is not None and exclusive_start_sk is not None
            if scan_forward:
                upper = f"{sk_prefix}\uffff"
                if exclusive_start_sk >= upper:
                    return []
                cond = cond & Key(sk_attr).between(exclusive_start_sk, upper)
            else:
                if exclusive_start_sk <= sk_prefix:
                    return []
                cond = cond & Key(sk_attr).between(sk_prefix, exclusive_start_sk)
            query_limit = limit + 1
        elif has_prefix:
            assert sk_prefix is not None
            cond = cond & Key(sk_attr).begins_with(sk_prefix)
        elif has_cursor:
            assert exclusive_start_sk is not None
            cond = cond & (
                Key(sk_attr).gt(exclusive_start_sk)
                if scan_forward
                else Key(sk_attr).lt(exclusive_start_sk)
            )
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": cond,
            "ScanIndexForward": scan_forward,
            "Limit": query_limit,
        }
        if index_name is not None:
            kwargs["IndexName"] = index_name
        resp = await asyncio.to_thread(self._table.query, **kwargs)
        items = [
            item
            for item in resp.get("Items", ())
            if not self._is_expired(item)
            and (
                not (has_prefix and has_cursor)
                or str(item.get(sk_attr, "")) != exclusive_start_sk
            )
        ]
        return items[:limit]

    async def batch_get_item(self, keys: list[tuple[str, str]]) -> list[dict[str, Any]]:
        if not keys:
            return []
        unique_keys = list(dict.fromkeys(keys))
        results: list[dict[str, Any]] = []
        for idx in range(0, len(unique_keys), 100):
            chunk = unique_keys[idx : idx + 100]
            request_items: dict[str, Any] = {
                self._table_name: {
                    "Keys": [{"PK": pk, "SK": sk} for pk, sk in chunk]
                }
            }
            for attempt in range(5):
                resp = await asyncio.to_thread(
                    self._resource.batch_get_item,
                    RequestItems=request_items,
                )
                for item in resp.get("Responses", {}).get(self._table_name, ()):
                    if not self._is_expired(item):
                        results.append(item)
                unprocessed = resp.get("UnprocessedKeys") or {}
                if not unprocessed or not unprocessed.get(self._table_name, {}).get("Keys"):
                    break
                request_items = unprocessed
                if attempt < 4:
                    await asyncio.sleep(0.05 * (2**attempt))
        return results

    async def batch_write_items(self, items: list[dict[str, Any]]) -> None:
        if not items:
            return
        for idx in range(0, len(items), 25):
            chunk = items[idx : idx + 25]
            request_items: dict[str, Any] = {
                self._table_name: [{"PutRequest": {"Item": item}} for item in chunk]
            }
            for attempt in range(5):
                resp = await asyncio.to_thread(
                    self._resource.batch_write_item,
                    RequestItems=request_items,
                )
                unprocessed = resp.get("UnprocessedItems") or {}
                if not unprocessed or not unprocessed.get(self._table_name):
                    break
                request_items = unprocessed
                if attempt < 4:
                    await asyncio.sleep(0.05 * (2**attempt))

    async def transact_put_unique(self, items: list[dict[str, Any]]) -> None:
        await self.transact_write_items(
            [{"action": "put", "item": item, "condition_not_exists": True} for item in items]
        )

    async def transact_write_items(self, operations: list[dict[str, Any]]) -> None:
        from boto3.dynamodb.types import TypeSerializer
        from botocore.exceptions import ClientError

        if not operations:
            return
        serializer = TypeSerializer()
        transact_items: list[dict[str, Any]] = []
        for op in operations:
            action = op["action"]
            if action == "put":
                put_payload: dict[str, Any] = {
                    "TableName": self._table_name,
                    "Item": {k: serializer.serialize(v) for k, v in op["item"].items()},
                }
                if op.get("condition_not_exists"):
                    put_payload["ConditionExpression"] = (
                        "attribute_not_exists(PK) AND attribute_not_exists(SK)"
                    )
                transact_items.append({"Put": put_payload})
            elif action == "delete":
                del_payload: dict[str, Any] = {
                    "TableName": self._table_name,
                    "Key": {
                        "PK": serializer.serialize(op["pk"]),
                        "SK": serializer.serialize(op["sk"]),
                    },
                }
                if op.get("condition_exists"):
                    del_payload["ConditionExpression"] = (
                        "attribute_exists(PK) AND attribute_exists(SK)"
                    )
                transact_items.append({"Delete": del_payload})
            elif action == "update":
                expr, names, values = _build_update_expression(
                    set_values=op.get("set_values"),
                    set_if_not_exists=op.get("set_if_not_exists"),
                    add_values=op.get("add_values"),
                    remove_attrs=op.get("remove_attrs"),
                )
                upd_payload: dict[str, Any] = {
                    "TableName": self._table_name,
                    "Key": {
                        "PK": serializer.serialize(op["pk"]),
                        "SK": serializer.serialize(op["sk"]),
                    },
                    "UpdateExpression": expr,
                    "ExpressionAttributeNames": names,
                }
                if values:
                    upd_payload["ExpressionAttributeValues"] = {
                        k: serializer.serialize(v) for k, v in values.items()
                    }
                if op.get("condition_exists"):
                    upd_payload["ConditionExpression"] = (
                        "attribute_exists(PK) AND attribute_exists(SK)"
                    )
                transact_items.append({"Update": upd_payload})
            else:
                raise ValueError(f"Unsupported transaction action: {action}")

        try:
            await asyncio.to_thread(
                self._client.transact_write_items,
                TransactItems=transact_items,
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "TransactionCanceledException":
                raise ConditionalCheckFailedError(str(exc)) from exc
            raise
