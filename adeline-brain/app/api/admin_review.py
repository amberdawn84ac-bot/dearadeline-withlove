"""Authenticated, read-only dashboard for canonical lesson review."""

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from app.api.middleware import get_current_user_id, require_role
from app.curriculum.pending_review_html import REVIEW_PAGE_HEADERS, render_pending_review
from app.schemas.api_models import UserRole

router = APIRouter(prefix="/admin", tags=["admin-review"])


@router.get(
    "/canonicals",
    response_class=HTMLResponse,
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
async def canonical_review_page(
    user_id: str = Depends(get_current_user_id),
) -> HTMLResponse:
    """List pending drafts without a browser-side publication action."""
    from app.connections.canonical_store import canonical_store

    pending = await canonical_store.list_pending()
    return HTMLResponse(content=render_pending_review(pending), headers=REVIEW_PAGE_HEADERS)
