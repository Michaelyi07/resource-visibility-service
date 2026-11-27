"""resource_visibility — visibility filtering & member-side query service.

S3-MATCH-008 deliverable: two service functions for the mini-program
resource hall (pages & HTTP controllers live in S3-MINI):

- list_visible_items(member_ctx, filters, page)
- get_visible_item(member_ctx, id)

All fictional data; no client names; configuration via environment only.
"""

from .contexts import ItemFilters, MemberContext, PageRequest
from .serializer import FORBIDDEN_FIELDS, WHITELIST, serialize_item
from .service import get_visible_item, list_visible_items

__all__ = [
    "MemberContext",
    "ItemFilters",
    "PageRequest",
    "WHITELIST",
    "FORBIDDEN_FIELDS",
    "serialize_item",
    "list_visible_items",
    "get_visible_item",
]
