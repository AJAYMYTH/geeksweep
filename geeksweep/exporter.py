"""Export installed applications inventory to HTML, CSV, and JSON."""

from __future__ import annotations

import csv
from datetime import datetime
import html
import json
from pathlib import Path

from . import __app_name__, __version__
from .models import AppEntry, format_date, format_size


def export_csv(apps: list[AppEntry], target: Path) -> None:
    with target.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "Name",
                "Package / ID",
                "Source",
                "Version",
                "Size (Bytes)",
                "Size",
                "Installed Date",
                "Reason",
                "Vendor / Origin",
                "Summary",
                "URL",
            ]
        )
        for app in apps:
            writer.writerow(
                [
                    app.name,
                    app.uninstall_ref or app.id,
                    app.source.value,
                    app.version,
                    app.size_bytes,
                    format_size(app.size_bytes),
                    format_date(app.install_time),
                    app.reason,
                    app.vendor or app.origin,
                    app.summary,
                    app.url,
                ]
            )


def export_json(apps: list[AppEntry], target: Path) -> None:
    payload = {
        "generated_by": f"{__app_name__} {__version__}",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "count": len(apps),
        "total_size_bytes": sum(a.size_bytes for a in apps),
        "applications": [
            {
                "id": a.id,
                "name": a.name,
                "source": a.source.value,
                "version": a.version,
                "size_bytes": a.size_bytes,
                "size": format_size(a.size_bytes),
                "installed_date": format_date(a.install_time),
                "arch": a.arch,
                "reason": a.reason,
                "vendor": a.vendor,
                "origin": a.origin,
                "summary": a.summary,
                "url": a.url,
                "desktop_file": a.desktop_file,
                "uninstall_ref": a.uninstall_ref,
            }
            for a in apps
        ],
    }
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def export_html(apps: list[AppEntry], target: Path) -> None:
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total_size = format_size(sum(a.size_bytes for a in apps))

    rows_html: list[str] = []
    for app in apps:
        name_html = html.escape(app.name)
        pkg_html = html.escape(app.uninstall_ref or app.id)
        if app.url and app.url.startswith(("https://", "http://")):
            name_cell = f'<a href="{html.escape(app.url, quote=True)}" target="_blank" rel="noopener">{name_html}</a>'
        else:
            name_cell = name_html
        rows_html.append(
            "<tr>"
            f"<td><div class='app-name'>{name_cell}</div><div class='pkg-id'>{pkg_html}</div></td>"
            f"<td><span class='badge'>{html.escape(app.source.value)}</span></td>"
            f"<td>{html.escape(app.version or '—')}</td>"
            f"<td class='num'>{html.escape(format_size(app.size_bytes))}</td>"
            f"<td>{html.escape(format_date(app.install_time))}</td>"
            f"<td>{html.escape(app.summary or '')}</td>"
            "</tr>"
        )

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(__app_name__)} — Installed Applications Report</title>
<style>
  :root {{
    color-scheme: light dark;
    --bg: #f8fafc; --fg: #0f172a; --muted: #64748b;
    --card: #ffffff; --border: #e2e8f0; --accent: #2563eb; --badge: #e0e7ff; --badge-fg: #1e3a8a;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #0f172a; --fg: #e2e8f0; --muted: #94a3b8;
      --card: #1e293b; --border: #334155; --accent: #60a5fa; --badge: #1e3a8a; --badge-fg: #dbeafe;
    }}
  }}
  body {{ font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--fg); margin: 0; padding: 28px; }}
  .wrap {{ max-width: 1200px; margin: 0 auto; }}
  header {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 12px; margin-bottom: 20px; }}
  h1 {{ margin: 0; font-size: 22px; }}
  .meta {{ color: var(--muted); font-size: 13px; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--border); vertical-align: top; }}
  th {{ font-weight: 600; font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
  tr:last-child td {{ border-bottom: none; }}
  .app-name {{ font-weight: 600; }}
  .app-name a {{ color: var(--accent); text-decoration: none; }}
  .app-name a:hover {{ text-decoration: underline; }}
  .pkg-id {{ color: var(--muted); font-size: 11px; font-family: ui-monospace, monospace; margin-top: 2px; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; background: var(--badge); color: var(--badge-fg); white-space: nowrap; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>{html.escape(__app_name__)} — Installed Applications</h1>
    <div class="meta">{len(apps)} items · Total reported size: {html.escape(total_size)} · Generated {html.escape(now_str)}</div>
  </header>
  <div class="card">
    <table>
      <thead>
        <tr>
          <th>Application</th>
          <th>Source</th>
          <th>Version</th>
          <th class="num">Size</th>
          <th>Installed</th>
          <th>Summary</th>
        </tr>
      </thead>
      <tbody>
        {''.join(rows_html)}
      </tbody>
    </table>
  </div>
</div>
</body>
</html>
"""
    target.write_text(doc, encoding="utf-8")
