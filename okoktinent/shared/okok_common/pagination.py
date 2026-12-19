"""Opaque cursor-based pagination shared across all collection endpoints."""
from __future__ import annotations

import base64
import json
from typing import Any

from rest_framework.response import Response


def _encode_cursor(offset: int) -> str:
    raw = json.dumps({"o": offset}).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        data = json.loads(raw)
        offset = int(data.get("o", 0))
        return max(offset, 0)
    except Exception:
        return 0


def paginate_queryset_response(queryset, request, serializer_cls, *, serializer_context: dict[str, Any] | None = None) -> Response:
    """Paginate queryset with opaque ?cursor=&limit=20 (max 100)."""
    cursor = request.query_params.get("cursor")
    try:
        limit = int(request.query_params.get("limit", 20))
    except (TypeError, ValueError):
        limit = 20
    limit = max(1, min(limit, 100))
    offset = _decode_cursor(cursor)

    items = list(queryset[offset : offset + limit + 1])
    has_more = len(items) > limit
    page_items = items[:limit]
    next_cursor = _encode_cursor(offset + limit) if has_more else None

    serializer = serializer_cls(page_items, many=True, context=serializer_context or {"request": request})
    return Response(
        {
            "data": serializer.data,
            "pagination": {
                "next_cursor": next_cursor,
                "has_more": has_more,
                "limit": limit,
            },
        }
    )
