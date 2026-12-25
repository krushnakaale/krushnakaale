"""Read only aggregate private repo counts and actor-attributed push dates.

No private repository name, commit SHA, ref, message or raw event ID is persisted.
"""
import hashlib
from urllib.parse import quote

from scripts.github_api import GitHubAPI, GitHubError
from scripts.push_streak import IST, personal_actor, timestamp


def private_event_key(event_id):
    return "private:" + hashlib.sha256(str(event_id).encode("utf-8")).hexdigest()


def private_snapshot(api, username, today):
    if (api.get("/user", dict).get("login") or "").casefold() != username.casefold():
        raise GitHubError("Private activity token belongs to a different account")
    ids = set()
    page = 1
    while True:
        repos = api.get(f"/user/repos?visibility=private&affiliation=owner&per_page=100&page={page}", list)
        for repo in repos:
            if (repo.get("private") is True and repo.get("id") is not None
                    and (repo.get("owner") or {}).get("login", "").casefold() == username.casefold()):
                ids.add(str(repo["id"]))
        if len(repos) < 100:
            break
        page += 1
    events = {}
    try:
        for page in range(1, 4):
            batch = api.get(f"/users/{quote(username, safe='')}/events?per_page=100&page={page}", list)
            for event in batch:
                if (event.get("type") != "PushEvent" or event.get("public") is not False
                        or not personal_actor(event.get("actor"), username) or not event.get("id")
                        or str((event.get("repo") or {}).get("id")) not in ids):
                    continue
                try:
                    day = timestamp(event["created_at"]).astimezone(IST).date()
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
                if day <= today:
                    events[private_event_key(event["id"])] = day.isoformat()
            if len(batch) < 100:
                break
    except GitHubError:
        # Count is still known; do not publish a misleading "private events enabled".
        return len(ids), None
    return len(ids), events


def load_private_snapshot(token, username, today):
    if not token:
        return None, None
    try:
        return private_snapshot(GitHubAPI(token), username, today)
    except (GitHubError, ValueError, TypeError, AttributeError):
        print("Private activity unavailable; continuing with public data only.")
        return None, None
