"""Refresh the public profile with optional, aggregate-only private activity."""
import os
from datetime import datetime
from scripts.github_api import GitHubAPI
from scripts.private_activity import load_private_snapshot
from scripts.profile_config import load_config
from scripts.push_streak import IST, refresh
from scripts.update_profile import ROOT, update


def main():
    username = load_config(ROOT / "config/profile.yml")["username"]
    public_api = GitHubAPI(os.environ.get("GH_TOKEN", ""))
    private_count, private_events = load_private_snapshot(
        os.environ.get("PRIVATE_ACTIVITY_TOKEN", ""), username, datetime.now(IST).date())
    update(ROOT, public_api, private_count=private_count)
    refresh(ROOT, public_api, username, private_events=private_events)


if __name__ == "__main__":
    main()
