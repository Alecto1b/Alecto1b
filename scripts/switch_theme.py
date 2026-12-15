from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Mapping


@dataclass(frozen=True)
class ScheduleWindow:
    start: tuple[int, int]
    end: tuple[int, int]


@dataclass(frozen=True)
class StatsPalette:
    title_color: str
    icon_color: str
    text_color: str
    ring_color: str


@dataclass(frozen=True)
class StreakPalette:
    ring: str
    fire: str
    curr_num: str
    side_nums: str
    curr_label: str
    side_labels: str
    dates: str


@dataclass(frozen=True)
class ThemeSpec:
    theme_id: str
    name: str
    schedule: ScheduleWindow | None
    header_alt: str
    divider_alt: str
    chibi_alt: str
    stack_alt: str
    stats_alt: str
    footer_alt: str
    stats: StatsPalette
    streak: StreakPalette


@dataclass(frozen=True)
class Manifest:
    timezone_offset_hours: int
    keepalive_days: int
    default_theme: str
    themes: Mapping[str, ThemeSpec]


@dataclass(frozen=True)
class SyncResult:
    theme_id: str
    theme_name: str
    changed: bool
    reason: str


def parse_month_day(value: str) -> tuple[int, int]:
    parts = value.split("-")
    if len(parts) != 2:
        raise ValueError(f"Invalid MM-DD date: {value}")
    return (int(parts[0]), int(parts[1]))


def load_manifest(path: Path) -> Manifest:
    raw = json.loads(path.read_text(encoding="utf-8"))
    themes: dict[str, ThemeSpec] = {}
    for theme_id, entry in raw["themes"].items():
        sched_raw = entry.get("schedule")
        schedule = (
            ScheduleWindow(
                start=parse_month_day(sched_raw["start"]),
                end=parse_month_day(sched_raw["end"]),
            )
            if sched_raw is not None
            else None
        )
        stats_raw = entry["stats"]
        streak_raw = entry["streak"]
        themes[theme_id] = ThemeSpec(
            theme_id=theme_id,
            name=entry["name"],
            schedule=schedule,
            header_alt=entry["header_alt"],
            divider_alt=entry["divider_alt"],
            chibi_alt=entry["chibi_alt"],
            stack_alt=entry["stack_alt"],
            stats_alt=entry["stats_alt"],
            footer_alt=entry["footer_alt"],
            stats=StatsPalette(
                title_color=stats_raw["title_color"],
                icon_color=stats_raw["icon_color"],
                text_color=stats_raw["text_color"],
                ring_color=stats_raw["ring_color"],
            ),
            streak=StreakPalette(
                ring=streak_raw["ring"],
                fire=streak_raw["fire"],
                curr_num=streak_raw["curr_num"],
                side_nums=streak_raw["side_nums"],
                curr_label=streak_raw["curr_label"],
                side_labels=streak_raw["side_labels"],
                dates=streak_raw["dates"],
            ),
        )
    return Manifest(
        timezone_offset_hours=int(raw["timezone_offset_hours"]),
        keepalive_days=int(raw["keepalive_days"]),
        default_theme=str(raw["default_theme"]),
        themes=themes,
    )


def date_in_window(target: date, window: ScheduleWindow) -> bool:
    md = (target.month, target.day)
    if window.start <= window.end:
        return window.start <= md <= window.end
    return md >= window.start or md <= window.end


def resolve_theme_id(manifest: Manifest, target: date, override: str | None = None) -> str:
    if override and override != "auto":
        if override not in manifest.themes:
            raise ValueError(f"Unknown theme override: {override}")
        return override
    for theme_id, spec in manifest.themes.items():
        if spec.schedule is not None and date_in_window(target, spec.schedule):
            return theme_id
    return manifest.default_theme


def find_optional_asset(theme_dir: Path, stem: str, extensions: tuple[str, ...]) -> str | None:
    for ext in extensions:
        candidate = theme_dir / f"{stem}.{ext}"
        if candidate.is_file():
            return candidate.name
    return None


def extract_existing_meta(readme_text: str) -> tuple[str | None, str | None]:
    match = re.search(
        r"<!--\s*seasonal-theme:\s*([a-z0-9-]+)\s*\|\s*sync:\s*([0-9-]+)\s*-->",
        readme_text,
    )
    if not match:
        return (None, None)
    return (match.group(1), match.group(2))


def days_since_last_commit(repo_root: Path, now_utc: datetime) -> int | None:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "log", "-1", "--format=%ct"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    commit_ts = datetime.fromtimestamp(int(proc.stdout.strip()), tz=timezone.utc)
    return max(0, (now_utc - commit_ts).days)


def render_readme(
    template: str,
    spec: ThemeSpec,
    theme_dir: Path,
    sync_stamp: str,
) -> str:
    header_file = find_optional_asset(theme_dir, "header", ("svg", "png", "gif")) or "header.png"
    divider_file = find_optional_asset(theme_dir, "divider", ("gif", "svg", "png"))
    divider_block = (
        f'\n<p align="center">\n'
        f'  <img src="./themes/{spec.theme_id}/{divider_file}" alt="{spec.divider_alt}" width="100%" />\n'
        f"</p>\n"
        if divider_file
        else ""
    )

    chibi_file = find_optional_asset(theme_dir, "klein-chibi", ("svg", "gif", "png"))
    chibi_block = (
        f'\n<img align="right" src="./themes/{spec.theme_id}/{chibi_file}" alt="{spec.chibi_alt}" width="235" />\n'
        if chibi_file
        else ""
    )
    chibi_clear = '\n<br clear="right" />\n' if chibi_file else ""

    stats_url = (
        "https://github-readme-stats-fast.vercel.app/api?username=Alecto1b"
        "&show_icons=true&hide_border=true&bg_color=00000000"
        f"&title_color={spec.stats.title_color}"
        f"&icon_color={spec.stats.icon_color}"
        f"&text_color={spec.stats.text_color}"
        f"&ring_color={spec.stats.ring_color}"
    )
    streak_url = (
        "https://streak-stats.demolab.com?user=Alecto1b"
        "&hide_border=true&background=00000000&stroke=6e768155"
        f"&ring={spec.streak.ring}"
        f"&fire={spec.streak.fire}"
        f"&currStreakNum={spec.streak.curr_num}"
        f"&sideNums={spec.streak.side_nums}"
        f"&currStreakLabel={spec.streak.curr_label}"
        f"&sideLabels={spec.streak.side_labels}"
        f"&dates={spec.streak.dates}"
    )

    replacements = {
        "{{THEME_ID}}": spec.theme_id,
        "{{SYNC_STAMP}}": sync_stamp,
        "{{HEADER_FILE}}": header_file,
        "{{HEADER_ALT}}": spec.header_alt,
        "{{DIVIDER_BLOCK}}": divider_block,
        "{{CHIBI_BLOCK}}": chibi_block,
        "{{CHIBI_CLEAR}}": chibi_clear,
        "{{STACK_ALT}}": spec.stack_alt,
        "{{STATS_ALT}}": spec.stats_alt,
        "{{FOOTER_ALT}}": spec.footer_alt,
        "{{STATS_URL}}": stats_url,
        "{{STREAK_URL}}": streak_url,
    }
    output = template
    for key, value in replacements.items():
        output = output.replace(key, value)
    return output


def load_template(repo_root: Path, theme_id: str) -> str:
    theme_template = repo_root / "themes" / theme_id / "README.template.md"
    if theme_template.is_file():
        return theme_template.read_text(encoding="utf-8")
    return (repo_root / "themes" / "README.template.md").read_text(encoding="utf-8")


def sync_profile_readme(
    repo_root: Path,
    target_date: date,
    override: str | None = None,
    days_since_commit: int | None = None,
) -> SyncResult:
    manifest = load_manifest(repo_root / "themes" / "manifest.json")
    readme_path = repo_root / "README.md"
    existing_text = readme_path.read_text(encoding="utf-8") if readme_path.is_file() else ""
    existing_theme, existing_stamp = extract_existing_meta(existing_text)

    theme_id = resolve_theme_id(manifest, target_date, override)
    spec = manifest.themes[theme_id]
    theme_dir = repo_root / "themes" / theme_id
    template = load_template(repo_root, theme_id)

    keepalive_due = (
        days_since_commit is not None and days_since_commit >= manifest.keepalive_days
    )
    theme_switched = existing_theme != theme_id
    sync_stamp = (
        target_date.isoformat()
        if (theme_switched or keepalive_due or existing_stamp is None)
        else existing_stamp
    )

    rendered = render_readme(template, spec, theme_dir, sync_stamp)
    if rendered == existing_text:
        return SyncResult(
            theme_id=theme_id,
            theme_name=spec.name,
            changed=False,
            reason="unchanged",
        )

    readme_path.write_text(rendered, encoding="utf-8")
    reason = "theme-switch" if theme_switched else ("keepalive" if keepalive_due else "template-sync")
    return SyncResult(
        theme_id=theme_id,
        theme_name=spec.name,
        changed=True,
        reason=reason,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Switch GitHub profile README seasonal theme.")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--date", type=str, default=None, help="Override date (YYYY-MM-DD)")
    parser.add_argument("--theme", type=str, default="auto", help="Override theme id or 'auto'")
    args = parser.parse_args(argv)

    manifest = load_manifest(args.repo / "themes" / "manifest.json")
    now_utc = datetime.now(timezone.utc)
    if args.date:
        target = date.fromisoformat(args.date)
    else:
        tz = timezone(timedelta(hours=manifest.timezone_offset_hours))
        target = now_utc.astimezone(tz).date()

    elapsed_days = days_since_last_commit(args.repo, now_utc)
    result = sync_profile_readme(
        repo_root=args.repo,
        target_date=target,
        override=args.theme,
        days_since_commit=elapsed_days,
    )
    print(f"theme={result.theme_id} changed={str(result.changed).lower()} reason={result.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
