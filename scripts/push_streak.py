"""Persist observed public push days in IST and render a compact dashboard."""
import json
import hashlib
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from html import escape

IST = timezone(timedelta(hours=5, minutes=30))

# Owner-confirmed local identity; scoped to this one repository, never global.
LOCAL_IDENTITIES = {
    ("krushnakaale", "bhaiai-your-personal-ai"): ("krushna kale", "krushna@bhaiai.local"),
}
RECENT_DAYS = 7


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Missing timezone")
    return parsed


def personal_actor(actor, username):
    login = (actor or {}).get("login", "")
    return (login.casefold() == username.casefold()
            and not login.casefold().endswith("[bot]")
            and (actor or {}).get("type", "").casefold() != "bot")


def add_event(events_by_id, event, username, today):
    if (event.get("type") != "PushEvent" or event.get("public") is False
            or not personal_actor(event.get("actor"), username) or not event.get("id")):
        return
    try:
        day = timestamp(event["created_at"]).astimezone(IST).date()
    except (ValueError, KeyError, TypeError, AttributeError):
        return
    if day <= today:
        event_id = str(event["id"])
        private_key = "private:" + hashlib.sha256(event_id.encode("utf-8")).hexdigest()
        if private_key not in events_by_id:
            events_by_id.setdefault(event_id, day.isoformat())


def collect(api, username, previous, today):
    events_by_id = dict(previous)
    for page in range(1, 4):
        events = api.get(f"/users/{username}/events/public?per_page=100&page={page}", list)
        for event in events:
            add_event(events_by_id, event, username, today)
        if len(events) < 100:
            break
    return events_by_id


def recent_repositories(api, username, today):
    for page in range(1, 5):
        repos = api.get(f"/users/{username}/repos?per_page=100&type=owner&page={page}", list)
        for repo in repos:
            if (repo.get("private") or repo.get("fork") or repo.get("archived")
                    or repo.get("name", "").casefold() == username.casefold()
                    or (repo.get("owner") or {}).get("login", username).casefold() != username.casefold()):
                continue
            if not repo.get("pushed_at") or not repo.get("default_branch"):
                continue
            try:
                pushed = timestamp(repo["pushed_at"])
                day = pushed.astimezone(IST).date()
                if today - timedelta(days=RECENT_DAYS) <= day <= today:
                    yield repo, pushed, day
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        if len(repos) < 100:
            break


def personal_commit(item, username, repo_name):
    alias = LOCAL_IDENTITIES.get((username.casefold(), repo_name.casefold()))
    for role in ("author", "committer"):
        mapped = item.get(role)
        raw = item["commit"].get(role) or {}
        if mapped is not None:
            if not personal_actor(mapped, username):
                return False
        elif not alias or (raw.get("name", "").casefold(), raw.get("email", "").casefold()) != alias:
            return False
    return True


def corroborated_push_days(api, username, today, events_by_id=None):
    """Prefer actor-attributed repo PushEvents, then conservative day-only evidence.

    Repository timestamps and commit identity are corroboration, not proof of who
    pushed. Never manufacture a PushEvent ID or count a commit as an event.
    """
    from urllib.parse import quote
    if events_by_id is None:
        events_by_id = {}
    days = set()
    for repo, pushed, day in recent_repositories(api, username, today):
        path = f"/repos/{username}/{quote(repo['name'], safe='')}"
        # Public repository feeds may contain events missing in the user feed.
        # Collect the same real IDs into one ledger to prevent double counting.
        repo_pushes = []
        try:
            for page in range(1, 4):
                events = api.get(f"{path}/events?per_page=100&page={page}", list)
                for event in events:
                    add_event(events_by_id, event, username, today)
                    if event.get("type") == "PushEvent":
                        repo_pushes.append(event)
                if len(events) < 100:
                    break
        except RuntimeError:
            pass  # Some repositories or tokens cannot read the optional feed.
        try:
            # If the repository feed already names a different actor for the
            # latest push, do not use HEAD metadata to override that evidence.
            conflicting = any(
                not personal_actor(event.get("actor"), username)
                and abs((timestamp(event["created_at"]) - pushed).total_seconds()) <= 120
                for event in repo_pushes
                if event.get("created_at")
            )
            if conflicting:
                continue
            head = api.get(f"{path}/commits?sha={quote(repo['default_branch'], safe='')}&per_page=1", list)
            if not head or not personal_commit(head[0], username, repo["name"]):
                continue
            committed = timestamp(head[0]["commit"]["committer"]["date"])
            # Avoid stale HEADs, future commits and unrelated repo updates.
            if (committed.astimezone(IST).date() == day
                    and timedelta(0) <= pushed - committed <= timedelta(minutes=10)):
                days.add(day)
        except (ValueError, KeyError, TypeError, AttributeError, RuntimeError):
            continue
    return days


def scores(days, today):
    days = {d for d in days if d <= today}
    cursor = today if today in days else today - timedelta(days=1)
    current = 0
    while cursor in days:
        current += 1
        cursor -= timedelta(days=1)
    longest = run = 0
    last = None
    for day in sorted(days):
        run = run + 1 if last and day - last == timedelta(days=1) else 1
        longest = max(longest, run)
        last = day
    return current, longest, len(days)

def render(days, today, events_by_id, private_enabled=False):
    current, longest, total = scores(days, today)
    end = today if today in days else today - timedelta(days=1)
    start = end - timedelta(days=max(0, current-1))
    push_count = sum(start <= date.fromisoformat(d) <= end for d in events_by_id.values()) if current else 0
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="240" viewBox="0 0 1100 240" role="img">',
             '<title>Observed personal push streak in IST</title>',
             '<rect width="1100" height="240" fill="#0D1117"/>',
             '<g font-family="monospace">',
             '<text x="30" y="32" font-size="18" fill="#39FF88">DAILY PUSH STREAK // IST</text>',
             f'<text x="1070" y="32" text-anchor="end" font-size="13" fill="#C5D1DD">{"PUBLIC + PRIVATE" if private_enabled else "PUBLIC / PRIVATE NOT SYNCED"} · IST</text>']
    for x, label, value in zip((275, 825), ("RECORDED PUSH EVENTS", "CURRENT STREAK (DAYS)"), (push_count, current)):
        lines += [f'<text x="{x}" y="86" text-anchor="middle" font-size="38" fill="#39FF88">{value}</text>',
                  f'<text x="{x}" y="110" text-anchor="middle" font-size="15" fill="#C5D1DD">{label}</text>']
    for i in range(7):
        day = today - timedelta(days=6-i)
        x = 30 + i * 150
        color = "#164D2C" if day in days else "#212B32"
        lines += [f'<rect x="{x}" y="132" width="140" height="44" rx="6" fill="{color}"/>',
                  f'<text x="{x+70}" y="159" text-anchor="middle" font-size="16" fill="#DCE8E4">{day.strftime("%a %d")}</text>']
    lines += ['<text x="550" y="213" text-anchor="middle" font-size="13" fill="#A0B0BC">Streak: personal events + corroborated repo push dates + historical days · IST</text>', '</g></svg>']
    return "\n".join(lines)

def version_streak_image(markdown, svg):
    version = hashlib.sha256(svg.encode("utf-8")).hexdigest()[:16]
    return re.sub(r"assets/push-streak\.svg(?:\?v=[^\s)\"<>]+)?",
                  "assets/push-streak.svg?v=" + version, markdown)


def refresh(root, api, username, private_events=None):
    history = root / "assets/push-days.json"
    previous = {date.fromisoformat(d) for d in json.loads(history.read_text())} if history.exists() else set()
    today = datetime.now(IST).date()
    ledger = root / 'assets/push-events.json'
    recorded = json.loads(ledger.read_text(encoding='utf-8')) if ledger.exists() else {}
    events_by_id = collect(api, username, recorded, today)
    corroborated = corroborated_push_days(api, username, today, events_by_id)
    public_hashes = {"private:" + hashlib.sha256(event_id.encode("utf-8")).hexdigest()
                     for event_id in events_by_id if not event_id.startswith("private:")}
    for key, day in (private_events or {}).items():
        if key not in public_hashes:
            events_by_id.setdefault(key, day)
    days = previous | {date.fromisoformat(d) for d in events_by_id.values()} | corroborated
    # Personal events and corroborated default-branch push dates are persisted
    # so later scheduled runs cannot erase already observed activity.
    ledger.write_text(json.dumps(events_by_id, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    history.write_text(json.dumps(sorted(d.isoformat() for d in days), indent=2) + "\n", encoding="utf-8")
    svg = render(days, today, events_by_id, private_enabled=private_events is not None)
    (root / "assets/push-streak.svg").write_text(svg, encoding="utf-8")
    readme = root / "README.md"
    if readme.exists():
        original = readme.read_text(encoding="utf-8")
        updated = version_streak_image(original, svg)
        if updated != original:
            readme.write_text(updated, encoding="utf-8")
