"""Summarize selected public GitHub events."""
from urllib.parse import quote
from datetime import datetime, timedelta, timezone
from scripts.push_streak import timestamp, personal_commit, personal_actor

EVENTS = {
    "PushEvent": "Pushed to",
    "PullRequestEvent": "Updated a pull request in",
    "ReleaseEvent": "Published a release in",
    "CreateEvent": "Created a Git ref in",
    "IssuesEvent": "Updated an issue in",
    "IssueCommentEvent": "Commented on an issue in",
    "PullRequestReviewEvent": "Reviewed a pull request in",
    "ForkEvent": "Forked a repository from",
    "WatchEvent": "Starred a repository in",
}


def public_activity(api, username, repositories=(), now=None):
    now = now or datetime.now(timezone.utc)
    events = api.get(f"/users/{username}/events/public?per_page=100", list)
    activity = {}
    observed_pushes = set()
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("GitHub returned invalid public activity")
        label = EVENTS.get(event.get("type"))
        repository = event.get("repo")
        name = repository.get("name") if isinstance(repository, dict) else None
        stamp = event.get("created_at")
        if not label or not isinstance(name, str) or not isinstance(stamp, str) or event.get("public") is False:
            continue
        if event.get("actor") and not personal_actor(event["actor"], username):
            continue
        if name.casefold() == f"{username}/{username}".casefold():
            continue
        try:
            moment = timestamp(stamp).astimezone(timezone.utc)
        except (ValueError, TypeError, AttributeError):
            continue
        if moment > now:
            continue
        key = (label, name, f"https://github.com/{quote(name)}", moment.date())
        activity[key] = max(moment, activity.get(key, moment))
        if event.get("type") == "PushEvent":
            observed_pushes.add((name.casefold(), moment.date()))

    # The public account feed can lag. Repository metadata with a recent
    # personal HEAD is displayed separately, never as an actual PushEvent.
    for repo in repositories:
        if (repo.get("private") or repo.get("visibility", "public") != "public"
                or repo.get("name", "").casefold() == username.casefold()):
            continue
        try:
            pushed = timestamp(repo["pushed_at"]).astimezone(timezone.utc)
            if not now - timedelta(days=7) <= pushed <= now:
                continue
            name = f"{username}/{repo['name']}"
            if (name.casefold(), pushed.date()) in observed_pushes:
                continue
            branch = quote(repo["default_branch"], safe="")
            head = api.get(f"/repos/{username}/{quote(repo['name'], safe='')}/commits?sha={branch}&per_page=1", list)
            if not head or not personal_commit(head[0], username, repo["name"]):
                continue
            committed = timestamp(head[0]["commit"]["committer"]["date"])
            if not timedelta(0) <= pushed - committed <= timedelta(minutes=10):
                continue
            key = ("Repo push (metadata)", name, f"https://github.com/{quote(name)}", pushed.date())
            activity[key] = pushed
        except (KeyError, ValueError, TypeError, AttributeError, RuntimeError):
            continue
    return sorted(activity, key=lambda row: (activity[row], row[:3]), reverse=True)[:5]
