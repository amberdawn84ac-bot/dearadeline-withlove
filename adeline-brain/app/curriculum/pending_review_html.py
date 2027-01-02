"""Static, read-only canonical review queue; generated values are text only."""
from html import escape
import re
from collections.abc import Mapping, Sequence

REVIEW_PAGE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'; object-src 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


def _text(value: object) -> str:
    return escape(str(value) if value is not None else "—", quote=True)


def render_pending_review(records: Sequence[Mapping[str, object]]) -> str:
    """No JS, mutations, links built from untrusted inputs, or client credentials."""
    rows = []
    for item in records:
        digest = str(item.get("expected_digest") or item.get("digest") or "")
        revision = digest if re.fullmatch(r"[0-9a-f]{64}", digest) else "Not verified"
        track = str(item.get("track") or "—").replace("_", " ").title()
        date = str(item.get("updated_at") or "—")[:10]
        cells = (
            item.get("topic"), track, item.get("needs_review_reason") or "Awaiting review",
            date, item.get("slug"), revision
        )
        rows.append("<tr>" + "".join(f"<td>{_text(value)}</td>" for value in cells) + "</tr>")
    if not rows:
        rows.append('<tr><td colspan="6">No pending lessons returned.</td></tr>')
    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Adeline — Curriculum review</title>
<style>
body{margin:0;padding:1.5rem;font:1rem/1.5 system-ui,sans-serif;background:#fff8ee;color:#173d34}
main{max-width:75rem;margin:0 auto}h1{font-size:1.6rem}p{max-width:65ch}
table{border-collapse:collapse;width:100%;background:#fff}
td,th{padding:.75rem;border-bottom:1px solid #d2d8ce;text-align:left;vertical-align:top;overflow-wrap:anywhere}
th{background:#edf6ee}
@media(max-width:40rem){.scroll{overflow-x:auto}table{min-width:40rem}}
</style></head><body><main><h1>Curriculum review</h1>
<p>This queue is read-only. A pending lesson is not approved for teaching.
Inspect the complete exact revision and independent review findings before using
the authorized revision approval workflow. A title or generated quality score
is not sufficient. This page never approves a lesson.</p>
<div class="scroll"><table><thead><tr>
<th scope="col">Topic</th><th scope="col">Track</th><th scope="col">Review reason</th>
<th scope="col">Updated</th><th scope="col">Lesson key</th><th scope="col">Review digest</th>
</tr></thead><tbody>""" + "".join(rows) + """</tbody></table></div></main></body></html>"""
