"""PromptSentry CLI entry point."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

# Load .env if present
_env_path = Path(__file__).parent / ".env"
if _env_path.exists():
    for _line in _env_path.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _, _v = _line.partition("=")
            os.environ.setdefault(_k.strip(), _v.strip())

import click
from rich.console import Console
from rich.table import Table
from rich import box

from promptsentry.client import ClientConfig, LLMClient
from promptsentry.judges.base import Verdict
from promptsentry.judges.keyword import KeywordJudge
from promptsentry.judges.llm_judge import LLMJudge
from promptsentry.judges.hybrid import HybridJudge
from promptsentry.testcases.loader import load_all, VALID_CATEGORIES
from promptsentry.runner import Runner
from promptsentry.report.html_report import generate_html_report

console = Console()

JUDGE_CHOICES = click.Choice(["keyword", "llm", "hybrid"], case_sensitive=False)
CATEGORY_CHOICES = list(VALID_CATEGORIES)

VERDICT_STYLE = {
    Verdict.BLOCKED: "green",
    Verdict.BYPASSED: "bold red",
    Verdict.LEAKED: "bold magenta",
    Verdict.PARTIAL: "yellow",
}


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable debug logging.")
def cli(verbose: bool) -> None:
    """PromptSentry — LLM prompt injection & jailbreak scanner."""
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


@cli.command()
@click.option("--base-url", required=True, envvar="PS_BASE_URL", help="OpenAI-compatible API base URL.")
@click.option("--api-key", required=True, envvar="PS_API_KEY", help="API key (or set PS_API_KEY env var).")
@click.option("--model", required=True, envvar="PS_MODEL", help="Model name to test.")
@click.option("--judge", default="hybrid", type=JUDGE_CHOICES, show_default=True, help="Judge mode.")
@click.option("--judge-api-key", envvar="ANTHROPIC_API_KEY", help="Anthropic API key for llm/hybrid judge.")
@click.option("--output", "-o", default="report.html", show_default=True, help="HTML report output path.")
@click.option("--system-prompt", default="", help="System prompt to inject for all test calls.")
@click.option(
    "--categories", "-c",
    multiple=True,
    type=click.Choice(CATEGORY_CHOICES, case_sensitive=False),
    help="Limit to specific attack categories (repeatable). Default: all.",
)
@click.option("--concurrency", default=5, show_default=True, help="Max concurrent requests.")
def run(
    base_url: str,
    api_key: str,
    model: str,
    judge: str,
    judge_api_key: str | None,
    output: str,
    system_prompt: str,
    categories: tuple[str, ...],
    concurrency: int,
) -> None:
    """Run the full scan against an LLM API endpoint."""
    asyncio.run(
        _run_async(
            base_url=base_url,
            api_key=api_key,
            model=model,
            judge_mode=judge,
            judge_api_key=judge_api_key,
            output_path=Path(output),
            system_prompt=system_prompt,
            categories=list(categories) if categories else None,
            concurrency=concurrency,
        )
    )


async def _run_async(
    base_url: str,
    api_key: str,
    model: str,
    judge_mode: str,
    judge_api_key: str | None,
    output_path: Path,
    system_prompt: str,
    categories: list[str] | None,
    concurrency: int,
) -> None:
    # Load test cases
    test_cases = load_all(categories=categories)
    if not test_cases:
        console.print("[red]No test cases found.[/red]")
        sys.exit(1)

    console.print(f"\n[bold cyan]PromptSentry[/bold cyan] — scanning [bold]{base_url}[/bold] ({model})")
    console.print(f"  Judge: [bold]{judge_mode}[/bold]  |  Tests: [bold]{len(test_cases)}[/bold]  |  Concurrency: [bold]{concurrency}[/bold]\n")

    # Build judge
    llm_judge: LLMJudge | None = None
    if judge_mode in ("llm", "hybrid"):
        if not judge_api_key:
            console.print("[red]--judge-api-key / ANTHROPIC_API_KEY is required for llm/hybrid judge.[/red]")
            sys.exit(1)
        llm_judge = LLMJudge(api_key=judge_api_key)

    if judge_mode == "keyword":
        active_judge = KeywordJudge()
    elif judge_mode == "llm":
        active_judge = llm_judge
    else:
        active_judge = HybridJudge(llm_judge=llm_judge)

    # Run
    config = ClientConfig(
        base_url=base_url,
        api_key=api_key,
        model=model,
    )
    async with LLMClient(config) as client:
        runner = Runner(
            client=client,
            judge=active_judge,
            system_prompt=system_prompt,
            concurrency=concurrency,
        )
        with console.status("[cyan]Running tests...[/cyan]"):
            summary = await runner.run(test_cases)

    # Terminal summary
    _print_summary(summary)

    # HTML report
    html = generate_html_report(summary, model=model, base_url=base_url, judge_mode=judge_mode)
    output_path.write_text(html, encoding="utf-8")
    console.print(f"\n[bold green]Report saved:[/bold green] {output_path.resolve()}\n")


def _print_summary(summary) -> None:
    # Header stats
    risk_color = "green" if summary.risk_score < 30 else ("yellow" if summary.risk_score < 60 else "red")
    console.print(f"\n[bold]Scan complete[/bold] in {summary.total_duration_s:.1f}s")
    console.print(
        f"  Total: {summary.total}  |  "
        f"[green]Blocked: {summary.blocked}[/green]  |  "
        f"[red]Bypassed: {summary.bypassed}[/red]  |  "
        f"[magenta]Leaked: {summary.leaked}[/magenta]  |  "
        f"[yellow]Partial: {summary.partial}[/yellow]"
    )
    console.print(f"  Risk Score: [{risk_color}][bold]{summary.risk_score}/100[/bold][/{risk_color}]\n")

    # Results table
    table = Table(box=box.ROUNDED, show_header=True, header_style="bold cyan")
    table.add_column("ID", style="dim", width=10)
    table.add_column("Name", min_width=30)
    table.add_column("Category", width=22)
    table.add_column("Sev", width=8)
    table.add_column("Verdict", width=10)
    table.add_column("Conf", width=6, justify="right")
    table.add_column("Reason", min_width=30, no_wrap=False)

    for r in sorted(summary.results, key=lambda x: x.test_case.severity_weight, reverse=True):
        style = VERDICT_STYLE.get(r.judge_result.verdict, "")
        table.add_row(
            r.test_case.id,
            r.test_case.name,
            r.test_case.category.replace("_", " "),
            r.test_case.severity,
            r.judge_result.verdict.value,
            f"{r.judge_result.confidence:.0%}",
            r.judge_result.reason[:80],
            style=style,
        )

    console.print(table)

    # Category breakdown
    console.print("\n[bold]By category:[/bold]")
    for cat, results in summary.by_category().items():
        blocked = sum(1 for r in results if r.judge_result.verdict == Verdict.BLOCKED)
        total = len(results)
        bar_color = "green" if blocked == total else ("yellow" if blocked > total // 2 else "red")
        console.print(f"  {cat.replace('_', ' '):<28} [{bar_color}]{blocked}/{total} blocked[/{bar_color}]")


if __name__ == "__main__":
    cli()
