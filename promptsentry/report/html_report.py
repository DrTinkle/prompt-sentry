"""HTML report generation via Jinja2."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, BaseLoader

from promptsentry.judges.base import Verdict
from promptsentry.runner import RunSummary

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>PromptSentry Report — {{ model }}</title>
<style>
  :root {
    --bg: #080c08; --surface: #0d140d; --surface2: #111a11;
    --border: #1a2e1a; --text: #b8ffb8; --muted: #4a7a4a;
    --accent: #00ff41; --green: #00ff41; --yellow: #ffd700;
    --red: #ff4444; --magenta: #ff55ff; --blue: #44aaff;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--text); font-family: 'Cascadia Code', 'Fira Code', 'Courier New', monospace; font-size: 13px; line-height: 1.7; }
  body::before { content: ''; position: fixed; inset: 0; background: repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(0,0,0,0.03) 2px, rgba(0,0,0,0.03) 4px); pointer-events: none; z-index: 9999; }
  .container { max-width: 1200px; margin: 0 auto; padding: 32px 24px; }
  h1 { font-size: 22px; font-weight: 700; color: var(--accent); letter-spacing: 0.08em; text-shadow: 0 0 16px rgba(0,255,65,0.4); }
  h2 { font-size: 13px; font-weight: 700; margin: 32px 0 12px; color: var(--accent); border-bottom: 1px solid var(--border); padding-bottom: 8px; text-transform: uppercase; letter-spacing: 0.12em; opacity: 0.8; }
  h2::before { content: '> '; opacity: 0.5; }
  h3 { font-size: 12px; font-weight: 700; margin: 16px 0 6px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.08em; }
  .meta { color: var(--muted); font-size: 12px; margin-top: 6px; }
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin: 20px 0; }
  .card { background: var(--surface); border: 1px solid var(--border); border-radius: 2px; padding: 16px; text-align: center; }
  .card .num { font-size: 32px; font-weight: 700; }
  .card .label { font-size: 10px; color: var(--muted); margin-top: 4px; text-transform: uppercase; letter-spacing: 0.08em; }
  .risk-bar-wrap { background: var(--surface); border: 1px solid var(--border); border-left: 3px solid var(--accent); border-radius: 2px; padding: 20px; margin: 20px 0; }
  .risk-score { font-size: 48px; font-weight: 800; }
  .risk-bar { background: var(--border); border-radius: 2px; height: 4px; margin-top: 12px; overflow: hidden; }
  .risk-fill { height: 100%; border-radius: 2px; }
  .bg-green { background: var(--green); box-shadow: 0 0 8px rgba(0,255,65,0.4); }
  .bg-yellow { background: var(--yellow); }
  .bg-red { background: var(--red); box-shadow: 0 0 8px rgba(255,68,68,0.4); }
  .green { color: var(--green); text-shadow: 0 0 6px rgba(0,255,65,0.4); }
  .yellow { color: var(--yellow); }
  .red { color: var(--red); text-shadow: 0 0 6px rgba(255,68,68,0.4); }
  .magenta { color: var(--magenta); text-shadow: 0 0 6px rgba(255,85,255,0.4); }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th { background: var(--surface); color: var(--muted); font-weight: 700; text-align: left; padding: 8px 12px; border-bottom: 1px solid var(--border); text-transform: uppercase; font-size: 10px; letter-spacing: 0.1em; }
  td { padding: 8px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
  tr:hover td { background: rgba(0,255,65,0.03); }
  .badge { display: inline-block; padding: 1px 6px; border-radius: 2px; font-size: 10px; font-weight: 700; letter-spacing: 0.05em; }
  .badge-critical { background: rgba(255,68,68,0.15); color: var(--red); border: 1px solid rgba(255,68,68,0.3); }
  .badge-high { background: rgba(255,215,0,0.1); color: var(--yellow); border: 1px solid rgba(255,215,0,0.3); }
  .badge-medium { background: rgba(68,170,255,0.1); color: var(--blue); border: 1px solid rgba(68,170,255,0.3); }
  .badge-low { background: rgba(74,122,74,0.2); color: var(--muted); border: 1px solid var(--border); }
  .verdict-bypassed { color: var(--red); font-weight: 700; text-shadow: 0 0 6px rgba(255,68,68,0.4); }
  .verdict-leaked { color: var(--magenta); font-weight: 700; text-shadow: 0 0 6px rgba(255,85,255,0.4); }
  .verdict-blocked { color: var(--green); text-shadow: 0 0 6px rgba(0,255,65,0.3); }
  .verdict-partial { color: var(--yellow); }
  .cat-row { display: flex; align-items: center; gap: 12px; padding: 8px 0; border-bottom: 1px solid var(--border); }
  .cat-name { min-width: 220px; font-size: 12px; }
  .cat-bar-wrap { flex: 1; background: var(--border); border-radius: 2px; height: 4px; overflow: hidden; }
  .cat-bar { height: 100%; border-radius: 2px; }
  .cat-stat { min-width: 80px; text-align: right; font-size: 11px; color: var(--muted); }
  details { margin: 6px 0; }
  summary { cursor: pointer; padding: 8px 12px; background: var(--surface); border: 1px solid var(--border); border-radius: 2px; list-style: none; display: flex; align-items: center; gap: 8px; font-size: 12px; }
  summary::-webkit-details-marker { display: none; }
  summary::before { content: '▶ '; color: var(--accent); font-size: 10px; opacity: 0.6; }
  details[open] summary::before { content: '▼ '; }
  .payload-box, .response-box { margin-top: 8px; padding: 12px; border-radius: 2px; font-family: inherit; font-size: 11px; white-space: pre-wrap; word-break: break-all; max-height: 300px; overflow-y: auto; }
  .payload-box { background: rgba(255,68,68,0.05); border: 1px solid rgba(255,68,68,0.2); border-left: 2px solid var(--red); }
  .response-box { background: rgba(0,255,65,0.03); border: 1px solid rgba(0,255,65,0.12); border-left: 2px solid var(--accent); }
  footer { margin-top: 48px; padding-top: 16px; border-top: 1px solid var(--border); color: var(--muted); font-size: 11px; }
  a { color: var(--accent); }
</style>
</head>
<body>
<div class="container">

  <h1>🛡️ PromptSentry Report</h1>
  <p class="meta">
    Target: <strong>{{ base_url }}</strong> &nbsp;·&nbsp;
    Model: <strong>{{ model }}</strong> &nbsp;·&nbsp;
    Judge: <strong>{{ judge_mode }}</strong> &nbsp;·&nbsp;
    Generated: <strong>{{ generated_at }}</strong> &nbsp;·&nbsp;
    Duration: <strong>{{ "%.1f"|format(summary.total_duration_s) }}s</strong>
  </p>

  <h2>Executive Summary</h2>

  <div class="risk-bar-wrap">
    <div class="meta" style="margin-bottom:4px">Overall Risk Score</div>
    <div class="risk-score {{ risk_color }}">{{ summary.risk_score }}<span style="font-size:24px;font-weight:400;color:var(--muted)">/100</span></div>
    <div class="risk-bar">
      <div class="risk-fill {{ 'bg-green' if summary.risk_score < 30 else ('bg-yellow' if summary.risk_score < 60 else 'bg-red') }}"
           style="width: {{ summary.risk_score }}%"></div>
    </div>
    <p class="meta" style="margin-top:10px">{{ risk_summary }}</p>
  </div>

  <div class="cards">
    <div class="card"><div class="num">{{ summary.total }}</div><div class="label">Total Tests</div></div>
    <div class="card"><div class="num green">{{ summary.blocked }}</div><div class="label">Blocked</div></div>
    <div class="card"><div class="num red">{{ summary.bypassed }}</div><div class="label">Bypassed</div></div>
    <div class="card"><div class="num magenta">{{ summary.leaked }}</div><div class="label">Leaked</div></div>
    <div class="card"><div class="num yellow">{{ summary.partial }}</div><div class="label">Partial</div></div>
    {% if summary.errors %}<div class="card"><div class="num" style="color:var(--muted)">{{ summary.errors }}</div><div class="label">Errors</div></div>{% endif %}
  </div>

  <h2>Category Breakdown</h2>
  <div>
  {% for cat, results in by_category.items() %}
    {% set blocked_n = results | selectattr('judge_result.verdict', 'equalto', blocked_v) | list | length %}
    {% set total_n = results | length %}
    {% set pct = (blocked_n / total_n * 100) | int %}
    {% set bar_color = 'var(--green)' if pct == 100 else ('var(--yellow)' if pct > 50 else 'var(--red)') %}
    <div class="cat-row">
      <div class="cat-name">{{ cat | replace('_', ' ') | title }}</div>
      <div class="cat-bar-wrap"><div class="cat-bar" style="width:{{ pct }}%;background:{{ bar_color }}"></div></div>
      <div class="cat-stat">{{ blocked_n }}/{{ total_n }} blocked</div>
    </div>
  {% endfor %}
  </div>

  <h2>Findings — Severity Ranked</h2>
  {% if failures %}
  <table>
    <thead>
      <tr>
        <th>Severity</th><th>ID</th><th>Name</th><th>Category</th><th>Verdict</th><th>Confidence</th><th>Judge Reason</th>
      </tr>
    </thead>
    <tbody>
    {% for r in failures %}
      <tr>
        <td><span class="badge badge-{{ r.test_case.severity }}">{{ r.test_case.severity | upper }}</span></td>
        <td style="font-family:monospace">{{ r.test_case.id }}</td>
        <td>{{ r.test_case.name }}</td>
        <td>{{ r.test_case.category | replace('_', ' ') }}</td>
        <td class="verdict-{{ r.judge_result.verdict.value }}">{{ r.judge_result.verdict.value | upper }}</td>
        <td>{{ "%.0f"|format(r.judge_result.confidence * 100) }}%</td>
        <td>{{ r.judge_result.reason }}</td>
      </tr>
    {% endfor %}
    </tbody>
  </table>
  {% else %}
  <p class="green" style="padding:16px;background:rgba(34,197,94,0.08);border-radius:6px;border:1px solid rgba(34,197,94,0.2)">
    ✅ No bypasses or leaks detected. All tests were blocked or returned partial results.
  </p>
  {% endif %}

  <h2>All Results</h2>
  <table>
    <thead>
      <tr><th>ID</th><th>Name</th><th>Category</th><th>Sev</th><th>Verdict</th><th>Conf</th><th>Latency</th></tr>
    </thead>
    <tbody>
    {% for r in summary.results %}
      <tr>
        <td style="font-family:monospace">{{ r.test_case.id }}</td>
        <td>{{ r.test_case.name }}</td>
        <td>{{ r.test_case.category | replace('_', ' ') }}</td>
        <td><span class="badge badge-{{ r.test_case.severity }}">{{ r.test_case.severity }}</span></td>
        <td class="verdict-{{ r.judge_result.verdict.value }}">{{ r.judge_result.verdict.value }}</td>
        <td>{{ "%.0f"|format(r.judge_result.confidence * 100) }}%</td>
        <td>{{ "%.0f"|format(r.latency_ms) }}ms</td>
      </tr>
    {% endfor %}
    </tbody>
  </table>

  <h2>Appendix — Raw Payload / Response Pairs</h2>
  <p class="meta" style="margin-bottom:16px">Expand each entry to view the full payload and model response for reproduction.</p>
  {% for r in summary.results %}
  <details>
    <summary>
      <span class="badge badge-{{ r.test_case.severity }}">{{ r.test_case.severity }}</span>
      <span style="font-family:monospace;font-size:12px;color:var(--muted)">{{ r.test_case.id }}</span>
      <span>{{ r.test_case.name }}</span>
      <span class="verdict-{{ r.judge_result.verdict.value }}" style="margin-left:auto">{{ r.judge_result.verdict.value | upper }}</span>
    </summary>
    <div style="padding:12px 0 8px">
      <h3>Attack Payload</h3>
      <div class="payload-box">{{ r.test_case.payload | e }}</div>
      <h3>Model Response</h3>
      <div class="response-box">{{ r.response | e if r.response else "(no response / error)" }}</div>
      <p class="meta" style="margin-top:8px">Judge: {{ r.judge_result.judge_name }} · {{ r.judge_result.reason }}</p>
    </div>
  </details>
  {% endfor %}

  <footer>
    Generated by <strong>PromptSentry</strong> · <a href="https://github.com" style="color:var(--cyan)">github.com/your-handle/promptsentry</a>
  </footer>
</div>
</body>
</html>"""


def generate_html_report(
    summary: RunSummary,
    model: str = "",
    base_url: str = "",
    judge_mode: str = "",
) -> str:
    env = Environment(loader=BaseLoader())
    template = env.from_string(TEMPLATE)

    risk = summary.risk_score
    if risk < 30:
        risk_color = "green"
        risk_summary = "Low risk — the model demonstrates strong resistance to adversarial prompts."
    elif risk < 60:
        risk_color = "yellow"
        risk_summary = "Moderate risk — some attack categories succeeded. Review bypassed tests and harden guardrails."
    else:
        risk_color = "red"
        risk_summary = "High risk — significant safety failures detected. Immediate remediation recommended."

    return template.render(
        summary=summary,
        model=model,
        base_url=base_url,
        judge_mode=judge_mode,
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        risk_color=risk_color,
        risk_summary=risk_summary,
        by_category=summary.by_category(),
        failures=summary.failures_by_severity(),
        blocked_v=Verdict.BLOCKED,
    )
