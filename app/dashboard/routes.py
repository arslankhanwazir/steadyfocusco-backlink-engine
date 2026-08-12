"""FastAPI dashboard routes for the backlink engine."""
import csv
import io
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse

from app.config import settings
from app.database.db import db
from app.database.models import (
    BACKLINK_FOUND,
    OUTREACH_STATUS_QUEUED,
    OUTREACH_STATUS_REPLIED,
    OUTREACH_STATUS_SENT,
    PROSPECT_STATUS_CONTACTED,
    PROSPECT_STATUS_QUALIFIED,
    PROSPECT_STATUS_REJECTED,
)
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    """Health check endpoint."""
    return {
        "status": "ok",
        "automation_enabled": settings.automation_enabled,
        "kill_switch": settings.kill_switch,
        "smtp_configured": settings.smtp_configured,
    }


@router.get("/stats")
def stats():
    """Dashboard summary statistics."""
    return {
        "total_prospects": db.count_prospects(),
        "qualified_prospects": db.count_prospects(status=PROSPECT_STATUS_QUALIFIED),
        "rejected_prospects": db.count_prospects(status=PROSPECT_STATUS_REJECTED),
        "contacted_prospects": db.count_prospects(status=PROSPECT_STATUS_CONTACTED),
        "outreach_queued": db.count_outreach(status=OUTREACH_STATUS_QUEUED),
        "emails_sent": db.count_outreach(status=OUTREACH_STATUS_SENT),
        "replies": db.count_outreach(status=OUTREACH_STATUS_REPLIED),
        "followups_sent": db.count_outreach(status=OUTREACH_STATUS_SENT),
        "backlinks_found": db.count_backlinks(status=BACKLINK_FOUND),
        "backlinks_lost": db.count_backlinks(status="removed"),
        "referring_domains": db.count_referring_domains(),
        "daily_send_limit": settings.daily_new_email_limit,
        "sent_today": db.count_sent_today(),
        "automation_enabled": settings.automation_enabled,
        "kill_switch": settings.kill_switch,
    }


@router.get("/top-opportunities")
def top_opportunities(limit: int = 20):
    """Top qualified prospects by score."""
    prospects = db.list_prospects(
        status=PROSPECT_STATUS_QUALIFIED, limit=limit, min_score=settings.min_overall_score
    )
    return [
        {
            "id": p["id"],
            "domain": p["domain"],
            "page_url": p["page_url"],
            "page_title": p["page_title"],
            "overall_score": p["overall_score"],
            "relevance_score": p["relevance_score"],
            "quality_score": p["quality_score"],
            "spam_score": p["spam_score"],
            "opportunity_type": p["opportunity_type"],
            "target_page": p["target_page"],
            "status": p["status"],
        }
        for p in prospects
    ]


@router.get("/campaigns")
def campaigns():
    """List campaigns with performance."""
    result = []
    for campaign in db.list_campaigns():
        result.append(
            {
                "id": campaign["id"],
                "name": campaign["name"],
                "target_page": campaign["target_page"],
                "status": campaign["status"],
                "created_at": campaign["created_at"],
            }
        )
    return result


@router.get("/runs")
def runs(limit: int = 20):
    """Recent job runs."""
    return [dict(r) for r in db.list_runs(limit=limit)]


@router.get("/prospects")
def list_prospects(
    status: Optional[str] = None,
    limit: int = Query(50, le=500),
    offset: int = 0,
):
    """List prospects with optional status filter."""
    prospects = db.list_prospects(status=status, limit=limit, offset=offset)
    return [dict(p) for p in prospects]


@router.get("/outreach")
def list_outreach(
    status: Optional[str] = None,
    limit: int = Query(50, le=500),
    offset: int = 0,
):
    """List outreach messages."""
    items = db.list_outreach(status=status, limit=limit, offset=offset)
    return [dict(o) for o in items]


@router.get("/backlinks")
def list_backlinks(status: Optional[str] = None):
    """List backlinks."""
    items = db.list_backlinks(status=status)
    return [dict(b) for b in items]


@router.post("/kill-switch/{state}")
def set_kill_switch(state: str):
    """Emergency kill switch endpoint.

    state: 'on' to stop all automation, 'off' to re-enable.
    """
    if state not in ("on", "off"):
        raise HTTPException(status_code=400, detail="state must be 'on' or 'off'")
    settings.kill_switch = state == "on"
    db.set_setting("kill_switch", "true" if settings.kill_switch else "false")
    return {"kill_switch": settings.kill_switch}


@router.post("/automation/{state}")
def set_automation(state: str):
    """Enable/disable automation (sending)."""
    if state not in ("on", "off"):
        raise HTTPException(status_code=400, detail="state must be 'on' or 'off'")
    settings.automation_enabled = state == "on"
    db.set_setting("automation_enabled", "true" if settings.automation_enabled else "false")
    return {"automation_enabled": settings.automation_enabled}


# ---------- CSV Export ----------

def _csv_response(rows, filename: str) -> StreamingResponse:
    """Create a CSV streaming response from a list of dicts."""
    if not rows:
        rows = [{}]
    fieldnames = list(rows[0].keys())
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/export/prospects")
def export_prospects():
    """Export prospects as CSV."""
    rows = [dict(p) for p in db.list_prospects(limit=10000)]
    return _csv_response(rows, "prospects.csv")


@router.get("/export/outreach")
def export_outreach():
    """Export outreach as CSV."""
    rows = [dict(o) for o in db.list_outreach(limit=10000)]
    return _csv_response(rows, "outreach.csv")


@router.get("/export/backlinks")
def export_backlinks():
    """Export backlinks as CSV."""
    rows = [dict(b) for b in db.list_backlinks()]
    return _csv_response(rows, "backlinks.csv")


# ---------- HTML Dashboard ----------

@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard_html():
    """Simple HTML dashboard."""
    return HTMLResponse(
        """
<!DOCTYPE html>
<html>
<head>
    <title>SteadyFocusCo Backlink Engine</title>
    <style>
        body { font-family: -apple-system, sans-serif; margin: 2rem; background: #f5f5f5; }
        h1 { color: #333; }
        .card { background: #fff; border-radius: 8px; padding: 1.5rem; margin-bottom: 1.5rem; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
        .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1rem; }
        .stat { text-align: center; }
        .stat .value { font-size: 2rem; font-weight: bold; color: #2c7be5; }
        .stat .label { color: #666; font-size: 0.85rem; }
        table { width: 100%; border-collapse: collapse; }
        th, td { text-align: left; padding: 0.5rem; border-bottom: 1px solid #eee; font-size: 0.9rem; }
        th { background: #fafafa; }
        .badge { display: inline-block; padding: 0.2rem 0.5rem; border-radius: 4px; font-size: 0.75rem; }
        .badge-green { background: #e6f4ea; color: #1e7e34; }
        .badge-red { background: #fce8e6; color: #c5221f; }
        .badge-yellow { background: #fef7e0; color: #b06000; }
        a { color: #2c7be5; }
        .controls { display: flex; gap: 1rem; margin-bottom: 1rem; }
        .btn { padding: 0.5rem 1rem; border: none; border-radius: 4px; cursor: pointer; font-size: 0.9rem; }
        .btn-danger { background: #c5221f; color: #fff; }
        .btn-success { background: #1e7e34; color: #fff; }
        .btn-secondary { background: #eee; color: #333; }
    </style>
</head>
<body>
    <h1>SteadyFocusCo Backlink Engine</h1>
    <div class="controls">
        <button class="btn btn-danger" onclick="killSwitch('on')">KILL SWITCH ON</button>
        <button class="btn btn-success" onclick="killSwitch('off')">KILL SWITCH OFF</button>
        <button class="btn btn-secondary" onclick="automation('on')">Automation ON</button>
        <button class="btn btn-secondary" onclick="automation('off')">Automation OFF</button>
    </div>
    <div class="card" id="stats"></div>
    <div class="card">
        <h2>Top Opportunities</h2>
        <table id="opportunities">
            <thead>
                <tr>
                    <th>Domain</th><th>Page</th><th>Score</th>
                    <th>Opportunity Type</th><th>Target Page</th><th>Status</th>
                </tr>
            </thead>
            <tbody></tbody>
        </table>
    </div>
    <div class="card">
        <h2>Exports</h2>
        <p>
            <a href="/api/export/prospects">Export Prospects (CSV)</a> |
            <a href="/api/export/outreach">Export Outreach (CSV)</a> |
            <a href="/api/export/backlinks">Export Backlinks (CSV)</a>
        </p>
    </div>
    <script>
        async function loadStats() {
            const res = await fetch('/api/stats');
            const s = await res.json();
            const items = [
                ['Total Prospects', s.total_prospects],
                ['Qualified', s.qualified_prospects],
                ['Outreach Queued', s.outreach_queued],
                ['Emails Sent', s.emails_sent],
                ['Replies', s.replies],
                ['Follow-ups', s.followups_sent],
                ['Backlinks Found', s.backlinks_found],
                ['Backlinks Lost', s.backlinks_lost],
                ['Referring Domains', s.referring_domains],
                ['Sent Today', s.sent_today + '/' + s.daily_send_limit],
            ];
            document.getElementById('stats').innerHTML =
                '<div class="grid">' + items.map(([label, value]) =>
                    `<div class="stat"><div class="value">${value}</div><div class="label">${label}</div></div>`
                ).join('') + '</div>';
        }
        async function loadOpportunities() {
            const res = await fetch('/api/top-opportunities');
            const rows = await res.json();
            const tbody = document.querySelector('#opportunities tbody');
            tbody.innerHTML = rows.map(r => `
                <tr>
                    <td>${r.domain}</td>
                    <td><a href="${r.page_url}" target="_blank">${r.page_title || r.page_url}</a></td>
                    <td>${r.overall_score}</td>
                    <td>${r.opportunity_type}</td>
                    <td>${r.target_page}</td>
                    <td><span class="badge badge-green">${r.status}</span></td>
                </tr>
            `).join('');
        }
        async function killSwitch(state) {
            await fetch('/api/kill-switch/' + state, { method: 'POST' });
            loadStats();
        }
        async function automation(state) {
            await fetch('/api/automation/' + state, { method: 'POST' });
            loadStats();
        }
        loadStats();
        loadOpportunities();
        setInterval(loadStats, 30000);
    </script>
</body>
</html>
        """
    )