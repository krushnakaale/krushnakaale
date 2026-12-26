import io
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from xml.etree import ElementTree

from scripts.github_api import GitHubAPI, GitHubError
from scripts.markdown_renderer import project_cards, render_regions
from scripts.profile_config import load_config
from scripts.repository_manager import fetch_repositories, select_featured, select_repositories
from scripts.update_profile import ROOT, update


class GitHubTests(unittest.TestCase):
    @patch("scripts.github_api.urlopen")
    def test_success_with_token(self, open_url):
        open_url.return_value = io.BytesIO(b'{"followers": 1}')
        self.assertEqual(GitHubAPI("example-token").get("/users/test", dict), {"followers": 1})
        self.assertEqual(open_url.call_args.args[0].get_header("Authorization"), "Bearer example-token")

    @patch("scripts.github_api.time.sleep")
    @patch("scripts.github_api.urlopen")
    def test_http_and_timeout_handling(self, open_url, sleep):
        for code, headers, count in [(401, {}, 1), (404, {}, 1), (429, {"Retry-After": "1"}, 3),
                                     (403, {"X-RateLimit-Remaining": "0"}, 3), (503, {}, 3)]:
            with self.subTest(code=code):
                open_url.reset_mock()
                open_url.side_effect = HTTPError("https://api.github.com", code, "", headers, None)
                with self.assertRaisesRegex(GitHubError, str(code)):
                    GitHubAPI().get("/users/test", dict)
                self.assertEqual(open_url.call_count, count)
        open_url.side_effect = TimeoutError()
        with self.assertRaisesRegex(GitHubError, "Could not connect"):
            GitHubAPI().get("/users/test", dict)
        self.assertTrue(sleep.called)

    def test_pagination_and_empty_result(self):
        api = Mock()
        api.get.side_effect = [[{"name": f"repo-{i}"} for i in range(100)], [{"name": "last"}]]
        self.assertEqual(len(fetch_repositories(api, "test")), 101)
        self.assertTrue(api.get.call_args.args[0].endswith("page=2"))
        api.get.side_effect = None
        api.get.return_value = []
        self.assertEqual(fetch_repositories(api, "test"), [])


class RepositoryTests(unittest.TestCase):
    def test_sort_filter_and_featured(self):
        config = load_config(ROOT / "config/profile.yml")
        config.update(sort="most_starred", exclude_repositories=["skip"])
        repos = [{"name": "weak"}, {"name": "top", "stargazers_count": 2},
                 {"name": "skip"}, {"name": config["username"]}, {"name": "fork", "fork": True},
                 {"name": "old", "archived": True}, {"name": "private", "private": True}]
        public = select_repositories(repos, config)
        self.assertEqual([repo["name"] for repo in public], ["top", "weak"])
        self.assertEqual(select_featured(public, ["WEAK", "missing"]), [repos[0]])

    def test_markdown_escaping_and_missing_description(self):
        cards = project_cards("example", [{"name": "sample", "description": "[image] | <script>"},
                                          {"name": "blank"}])
        self.assertIn("&#91;image&#93; &#124; &lt;script&gt;", cards)
        self.assertIn("https://github.com/example/blank", cards)
        self.assertNotIn("None", cards)


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "assets").mkdir()
        # The live dashboard renders project cards over checked-in background photos.
        # Give the isolated test workspace the same required source assets.
        for background in ("developer-background.png", "hacker-background.png.png"):
            shutil.copy2(ROOT / "assets" / background, self.root / "assets" / background)
        shutil.copytree(ROOT / "config", self.root / "config")
        self.readme = self.root / "README.md"
        self.template = (ROOT / "README.template.md").read_text(encoding="utf-8")
        self.readme.write_text(self.template + "\nManual note.\n", encoding="utf-8")
        self.api = Mock()
        self.repos = [{"name": "Python-Projects", "language": "Python"}, {"name": "first"}]
        self.api.get.side_effect = self.response

    def response(self, path, expected):
        if "/repos?" in path:
            return self.repos
        if "/events/" in path:
            return [{"type": "PushEvent", "repo": {"name": "krushnakaale/Python-Projects"},
                     "created_at": "2026-11-23T10:00:00Z", "public": True}]
        if path.endswith("/languages"):
            return {"Python": 1200, "HTML": 300} if "/Python-Projects/" in path else {}
        return {"followers": 3}

    def test_update_changes_and_idempotence(self):
        self.assertTrue(update(self.root, self.api))
        before = self.readme.read_bytes()
        ElementTree.parse(self.root / "assets/github-stats.svg")
        ElementTree.parse(self.root / "assets/language-breakdown.svg")
        self.assertIn(b"Python", (self.root / "assets/language-breakdown.svg").read_bytes())
        self.assertTrue((self.root / "assets/featured-projects-developer.png").is_file())
        self.assertTrue((self.root / "assets/latest-repositories-hacker.png").is_file())
        self.assertTrue((self.root / "assets/activity-feed.svg").is_file())
        self.assertIn(b"assets/activity-feed.svg", before)
        self.assertIn(b"Manual note.", before)
        # A repository can appear in both Featured and Latest when recently pushed.
        self.assertEqual(before.count(b"https://github.com/krushnakaale/Python-Projects"), 2)
        self.assertFalse(update(self.root, self.api))
        self.assertEqual(self.readme.read_bytes(), before)
        self.repos = [{"name": "renamed"}, {"name": "added"}]
        self.assertTrue(update(self.root, self.api))
        current = self.readme.read_text(encoding="utf-8")
        self.assertIn("https://github.com/krushnakaale/renamed", current)
        self.assertIn("https://github.com/krushnakaale/added", current)
        self.assertNotIn("https://github.com/krushnakaale/first", current)

    def test_public_repo_count_includes_profile_forks_and_archived(self):
        self.repos = [
            {"name": "Python-Projects", "language": "Python"},
            {"name": "krushnakaale"},
            {"name": "fork", "fork": True},
            {"name": "archived", "archived": True},
            {"name": "private", "private": True},
            {"name": "internal", "private": True, "visibility": "internal"},
        ]
        update(self.root, self.api)
        self.assertIn("Public repositories 4", self.readme.read_text())
        svg = ElementTree.parse(self.root / "assets/github-stats.svg")
        nodes = svg.findall(".//{http://www.w3.org/2000/svg}text")
        self.assertEqual(next(node.text for node in nodes if node.get("x") == "193" and node.get("y") == "143"), "4")
        self.assertIn("1 tracked projects", (self.root / "assets/command-center.svg").read_text())

    def test_failed_api_preserves_existing_outputs(self):
        update(self.root, self.api)
        before = self.readme.read_bytes()
        stats = self.root / "assets/github-stats.svg"
        svg = stats.read_bytes()
        self.api.get.side_effect = GitHubError("unavailable")
        with self.assertRaises(GitHubError):
            update(self.root, self.api)
        self.assertEqual(self.readme.read_bytes(), before)
        self.assertEqual(stats.read_bytes(), svg)

    def test_invalid_markers_and_configuration(self):
        invalid = self.template.replace("<!-- STATS:END -->", "")
        with self.assertRaisesRegex(ValueError, "STATS"):
            render_regions(invalid)
        (self.root / "config/profile.yml").write_text("repository_limit: 0\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            update(self.root, self.api)
        self.api.get.assert_not_called()


class PushStreakTests(unittest.TestCase):
    def test_pending_today_preserves_yesterday_streak(self):
        from datetime import date, timedelta
        from scripts.push_streak import scores, collect
        today = date(2026, 12, 6)
        days = {today - timedelta(days=n) for n in range(1, 15)}
        self.assertEqual(scores(days, today)[0], 14)
        api = Mock()
        api.get.return_value = [
            {"id": "1", "type": "PushEvent", "actor": {"login": "github-actions[bot]"}, "created_at": "2026-12-06T02:00:00Z"},
            {"id": "2", "type": "PushEvent", "actor": {"login": "krushnakaale"}, "created_at": "2026-12-05T13:20:34Z"},
        ]
        self.assertEqual(collect(api, "krushnakaale", {}, today), {"2": "2026-12-05"})
        self.assertEqual(scores(days | {today}, today)[0], 15)


class CorroboratedPushTests(unittest.TestCase):
    def test_same_day_personal_head_only(self):
        from datetime import date
        from scripts.push_streak import corroborated_push_days
        api = Mock()
        def response(path, expected):
            if "/repos?" in path:
                return [{"name": name, "default_branch": "main",
                         "pushed_at": "2026-12-07T03:20:35Z"}
                        for name in ("valid", "bot", "mismatch")]
            return [{"author": {"login": "krushnakaale"},
                     "committer": {"login": "bot" if "/bot/" in path else "krushnakaale"},
                     "commit": {"committer": {"date": "2026-12-06T03:00:00Z" if "/mismatch/" in path else "2026-12-07T03:19:54Z"}}}]
        api.get.side_effect = response
        self.assertEqual(corroborated_push_days(api, "krushnakaale", date(2026, 12, 8)), {date(2026, 12, 7)})


    def test_repo_feed_recovers_real_ids_without_duplicates_or_bots(self):
        from datetime import date
        from scripts.push_streak import collect, corroborated_push_days
        api = Mock()
        day = date(2026, 12, 23)
        personal = {"id": "real-1", "type": "PushEvent", "public": True,
                    "actor": {"login": "krushnakaale"}, "created_at": "2026-12-23T03:19:46Z"}
        extra = dict(personal, id="real-2", created_at="2026-12-22T20:00:00Z")
        bot = dict(personal, id="bot", actor={"login": "github-actions[bot]", "type": "Bot"})
        private = dict(personal, id="private", public=False)
        future = dict(personal, id="future", created_at="2026-12-24T03:00:00Z")
        def response(path, expected):
            if "/users/" in path and "/events/" in path:
                return [personal]
            if "/repos?" in path:
                return [{"name": "valid", "default_branch": "main", "pushed_at": personal["created_at"]}]
            if "/events?" in path:
                return [personal, extra, bot, private, future]
            return []
        api.get.side_effect = response
        ledger = collect(api, "krushnakaale", {"old": "2026-12-22"}, day)
        self.assertEqual(corroborated_push_days(api, "krushnakaale", day, ledger), set())
        self.assertEqual(ledger, {"old": "2026-12-22", "real-1": "2026-12-23", "real-2": "2026-12-23"})

    def test_local_identity_is_scoped_and_cannot_override_other_actor(self):
        from datetime import date
        from scripts.push_streak import corroborated_push_days
        day = date(2026, 12, 23)
        stamp = "2026-12-23T03:19:46Z"
        raw = {"name": "Krushna Kale", "email": "krushna@bhaiai.local",
               "date": "2026-12-23T03:19:03Z"}
        alias_head = {"author": None, "committer": None,
                      "commit": {"author": raw, "committer": raw}}
        for label, name, head, events, expected in [
            ("confirmed alias", "bhaiAI-Your-Personal-AI", alias_head, [], {day}),
            ("unrelated repo", "other", alias_head, [], set()),
            ("mapped bot", "bhaiAI-Your-Personal-AI",
             dict(alias_head, committer={"login": "github-actions[bot]", "type": "Bot"}), [], set()),
            ("different mapped user", "bhaiAI-Your-Personal-AI",
             dict(alias_head, author={"login": "someone-else"}), [], set()),
            ("wrong raw email", "bhaiAI-Your-Personal-AI",
             dict(alias_head, commit={"author": dict(raw, email="other@example.org"), "committer": raw}), [], set()),
            ("stale same-day HEAD", "bhaiAI-Your-Personal-AI",
             dict(alias_head, commit={"author": raw, "committer": dict(raw, date="2026-12-23T01:00:00Z")}), [], set()),
            ("commit after push", "bhaiAI-Your-Personal-AI",
             dict(alias_head, commit={"author": raw, "committer": dict(raw, date="2026-12-23T03:20:00Z")}), [], set()),
            ("bot actually pushed", "bhaiAI-Your-Personal-AI", alias_head,
             [{"id": "bot", "type": "PushEvent", "actor": {"login": "github-actions[bot]"},
               "created_at": stamp}], set()),
        ]:
            with self.subTest(label=label):
                api = Mock()
                def response(path, expected_type):
                    if "/repos?" in path:
                        return [{"name": name, "default_branch": "main", "pushed_at": stamp}]
                    if "/events?" in path:
                        return events
                    return [head]
                api.get.side_effect = response
                ledger = {}
                self.assertEqual(corroborated_push_days(api, "krushnakaale", day, ledger), expected)
                self.assertEqual(ledger, {})  # Day evidence must not invent event IDs.

    def test_optional_repo_feed_failure_does_not_erase_history(self):
        from datetime import date
        from scripts.push_streak import corroborated_push_days
        api = Mock()
        api.get.side_effect = [
            [{"name": "valid", "default_branch": "main", "pushed_at": "2026-12-23T03:20:00Z"}],
            GitHubError("feed unavailable"),
            [{"author": {"login": "krushnakaale"}, "committer": {"login": "krushnakaale"},
              "commit": {"committer": {"date": "2026-12-23T03:19:00Z"}}}],
        ]
        ledger = {"old": "2026-12-22"}
        self.assertEqual(corroborated_push_days(api, "krushnakaale", date(2026, 12, 23), ledger),
                         {date(2026, 12, 23)})
        self.assertEqual(ledger, {"old": "2026-12-22"})


class StreakCacheTests(unittest.TestCase):
    def test_cache_key_changes_only_with_svg(self):
        from scripts.push_streak import version_streak_image
        original = "![streak](assets/push-streak.svg?v=old)"
        first = version_streak_image(original, "<svg>19</svg>")
        self.assertNotEqual(first, original)
        self.assertEqual(first, version_streak_image(first, "<svg>19</svg>"))
        self.assertNotEqual(first, version_streak_image(first, "<svg>20</svg>"))



class PrivateActivityTests(unittest.TestCase):
    def test_private_counts_and_events_are_aggregate_only(self):
        from datetime import date
        from scripts.private_activity import private_snapshot, private_event_key
        api = Mock()
        owner = {"login": "krushnakaale"}
        repo = {"id": 10, "private": True, "owner": owner, "name": "SECRET_REPO"}
        event = {"id": "123456", "type": "PushEvent", "public": False,
                 "actor": owner, "repo": {"id": 10, "name": "SECRET_REPO"},
                 "created_at": "2026-12-24T20:00:00Z"}
        api.get.side_effect = [
            owner,
            [repo, dict(repo, id=11), dict(repo, id=12, owner={"login": "other"}), dict(repo, id=13, private=False)],
            [event, event, dict(event, id="bot", actor={"login": "github-actions[bot]"}),
             dict(event, id="foreign", repo={"id": 12}), dict(event, id="public", public=True),
             dict(event, id="future", created_at="2026-12-26T00:00:00Z")],
        ]
        count, events = private_snapshot(api, "krushnakaale", date(2026, 12, 25))
        self.assertEqual(count, 2)
        self.assertEqual(events, {private_event_key("123456"): "2026-12-25"})
        self.assertNotIn("SECRET_REPO", str(events))
        self.assertNotIn("123456", str(events))

    def test_missing_token_and_wrong_identity(self):
        from datetime import date
        from scripts.private_activity import load_private_snapshot, private_snapshot
        self.assertEqual(load_private_snapshot("", "krushnakaale", date(2026, 12, 25)), (None, None))
        api = Mock()
        api.get.return_value = {"login": "other"}
        with self.assertRaises(GitHubError):
            private_snapshot(api, "krushnakaale", date(2026, 12, 25))

    def test_private_count_svg_unknown_and_total(self):
        from collections import Counter
        from scripts.statistics import render_stats
        metrics = [("Public repositories", 15), ("Project stars", 2), ("Project forks", 1), ("Followers", 4)]
        unknown = render_stats(metrics, Counter())
        known = render_stats(metrics, Counter(), private_count=3)
        self.assertIn("Private: not synced", unknown)
        self.assertIn("Private: 3", known)
        self.assertIn("TOTAL REPOS", known)
        self.assertIn(">18</text>", known)
        ElementTree.fromstring(known)

    def test_public_event_deduplicates_private_hash(self):
        from datetime import date
        from scripts.private_activity import private_event_key
        from scripts.push_streak import add_event
        ledger = {private_event_key("123"): "2026-12-25"}
        add_event(ledger, {"id": "123", "type": "PushEvent", "public": True,
                          "actor": {"login": "krushnakaale"}, "created_at": "2026-12-25T02:00:00Z"},
                  "krushnakaale", date(2026, 12, 25))
        self.assertEqual(len(ledger), 1)


class PublicActivityFreshnessTests(unittest.TestCase):
    def test_recent_public_metadata_appears_without_private_details(self):
        from datetime import datetime, timezone
        from scripts.activity import public_activity
        api = Mock()
        api.get.side_effect = [
            [{"type": "PushEvent", "repo": {"name": "krushnakaale/older"}, "public": True,
              "created_at": "2026-12-24T10:00:00Z"},
             {"type": "PushEvent", "repo": {"name": "SECRET_REPO"}, "public": False,
              "created_at": "2026-12-25T12:00:00Z"}],
            [{"author": {"login": "krushnakaale"}, "committer": {"login": "krushnakaale"},
              "commit": {"committer": {"date": "2026-12-25T12:52:09Z"}}}],
        ]
        repos = [{"name": "bhaiAI", "default_branch": "main", "pushed_at": "2026-12-25T12:52:25Z"},
                 {"name": "SECRET_REPO", "private": True, "default_branch": "main",
                  "pushed_at": "2026-12-25T12:55:00Z"}]
        rows = public_activity(api, "krushnakaale", repos, datetime(2026, 12, 25, 13, tzinfo=timezone.utc))
        self.assertEqual(rows[0][:2], ("Repo push (metadata)", "krushnakaale/bhaiAI"))
        self.assertNotIn("SECRET_REPO", str(rows))
        self.assertEqual(api.get.call_count, 2)

class ThemeTests(unittest.TestCase):
    def test_light_svg_preserves_geometry_and_dark_source(self):
        from scripts.theme_assets import light_svg
        source = '<svg xmlns="http://www.w3.org/2000/svg"><rect width="100" fill="#0D1117"/><text fill="#39FF88">15</text></svg>'
        light = light_svg(source)
        self.assertIn("#0D1117", source)
        self.assertIn("#f6f8fa", light)
        self.assertIn("#08783e", light)
        self.assertEqual(ElementTree.fromstring(light)[0].get("width"), "100")

    def test_picture_switch_is_idempotent_and_updates_cache(self):
        from scripts.theme_assets import theme_readme
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets").mkdir()
            dark = root / "assets/test.svg"
            light = root / "assets/test-light.svg"
            dark.write_text("dark")
            light.write_text("light")
            src = '![Example](assets/test.svg)\n<img src="assets/test.svg" width="48%" alt="Example"/>'
            first = theme_readme(root, src)
            self.assertEqual(first.count("<picture>"), 2)
            self.assertIn("prefers-color-scheme: light", first)
            self.assertIn('width="48%"', first)
            self.assertEqual(first, theme_readme(root, first))
            light.write_text("changed")
            self.assertNotEqual(first, theme_readme(root, first))


if __name__ == "__main__":
    unittest.main()
