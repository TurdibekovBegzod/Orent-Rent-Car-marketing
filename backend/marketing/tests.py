import json
import os
from typing import Any, Callable, Dict, List, Optional, Tuple
from unittest import mock

from django.contrib.auth import get_user_model
from cryptography.fernet import Fernet
from django.core import checks as django_checks
from django.test import Client, SimpleTestCase, TestCase, override_settings

from . import brands, checks, graph, meta_app, vault
from .graph import MetaError
from .models import AppKey, ReadinessReport, SavedBrand

MAIN_TOKEN = "EAAmainSystemUserToken0123456789"
IG_TOKEN = "IGAAinstagramLoginToken0123456789"
PAGE_TOKEN = "EAApageToken0123456789"

GRANTED = ["ads_management", "ads_read", "instagram_basic", "instagram_content_publish", "instagram_manage_messages",
           "pages_manage_metadata", "leads_retrieval", "pages_manage_ads", "pages_show_list"]


ORIENT = {"name": "Orient Rent", "instagram": "orientrentcar", "ig_user_id": "17841400001", "page_id": "1001001",
       "ad_account_id": "2002002", "competitors": ["legal_partners.uz"]}


def base_env(**more: str) -> Dict[str, str]:
    env = {"META_SYSTEM_USER_TOKEN": MAIN_TOKEN, "META_BRANDS": json.dumps({"orient": ORIENT}), "META_APP_SECRET": "app-secret",
           "META_VERIFY_TOKEN": "verify", "META_WEBHOOK_URL": "https://example.test/api/instagram/webhook/",
           "META_LEADFORM_PRIVACY_URL": "https://example.test/privacy"}
    env.update(more)
    return {k: v for k, v in env.items() if v != ""}


class FakeMeta:
    """Meta's Graph API for one brand that has everything: each answer by (method, path), some by the fields asked."""

    def __init__(self) -> None:
        self.calls: List[Tuple[str, str, Optional[str], Dict[str, Any]]] = []
        self.over: Dict[Tuple[str, str], Callable[[Dict[str, Any], Optional[str]], Dict[str, Any]]] = {}
        self.webhook_status = 403

    def __call__(self, method: str, path: str, token: Optional[str], env: Any, *, host: str = "",
                 **params: Any) -> Dict[str, Any]:
        self.calls.append((method, path, token, params))
        if (method, path) in self.over:
            return self.over[(method, path)](params, token)
        fields = str(params.get("fields") or "")
        if method == "POST":
            assert params.get("execution_options") == ["validate_only"], f"a real write to {path}"
            return {"success": True}
        if path == "me":
            if fields == "account_type":
                return {"account_type": "BUSINESS"}
            return {"id": "9", "name": "Orient Rent Car system", "username": "orientrentcar"}
        if path == "debug_token":
            return {"data": {"expires_at": 0, "type": "SYSTEM_USER", "scopes": GRANTED, "app_id": "55",
                             "application": "Orient Rent Car app"}}
        if path == "oauth/access_token":
            assert token is None and params["client_secret"] == "app-secret"
            return {"access_token": "APP|token"}
        if path == "me/permissions":
            return {"data": [{"permission": p, "status": "granted"} for p in GRANTED]}
        if path == "me/accounts":
            return {"data": [{"id": "1001001", "name": "Orient Rent", "tasks": ["MANAGE", "CREATE_CONTENT", "MESSAGING", "ADVERTISE"],
                              "instagram_business_account": {"id": "17841400001"}}]}
        if path == "17841400001":
            if fields.startswith("business_discovery"):
                return {"business_discovery": {"username": fields.split("(")[1].split(")")[0]}}
            return {"id": "17841400001", "username": "orientrentcar"}
        if path == "1001001":
            if fields == "business{id}":
                return {"business": {"id": "77"}}
            if fields == "access_token":
                return {"access_token": PAGE_TOKEN}
            if fields == "leadgen_tos_accepted":
                assert token == PAGE_TOKEN
                return {"leadgen_tos_accepted": True}
            return {"name": "Orient Rent", "instagram_business_account": {"id": "17841400001", "username": "orientrentcar"}}
        if path == "act_2002002":
            if fields == "business{id}":
                return {"business": {"id": "77"}}
            return {"name": "ORIENT Ads", "account_status": 1, "currency": "USD", "funding_source_details": {"id": "1"}}
        if path == "act_2002002/instagram_accounts":
            return {"data": [{"id": "17841400001", "username": "orientrentcar"}]}
        if path == "act_2002002/assigned_users":
            return {"data": [{"id": "9", "tasks": ["MANAGE", "ADVERTISE"]}]}
        if path == "act_2002002/campaigns":
            return {"data": [{"id": "c1", "objective": "OUTCOME_ENGAGEMENT"}]}
        if path == "17841400001/content_publishing_limit":
            return {"data": [{"quota_usage": 3, "config": {"quota_total": 100}}]}
        if path == "17841400001/media":
            return {"data": [{"id": "m1"}]}
        if path == "17841400001/conversations":
            return {"data": [{"id": "t1"}, {"id": "t2"}]}
        if path in ("1001001/subscribed_apps", "17841400001/subscribed_apps"):
            return {"data": [{"subscribed_fields": ["messages", "messaging_postbacks"]}]}
        raise AssertionError(f"unexpected Meta call: {method} {path} {params}")

    def status_of(self, url: str, params: Dict[str, Any]) -> int:
        assert params["hub.verify_token"] != "verify"
        return self.webhook_status


def by_id(answer: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {c["id"]: c for c in answer["brands"][0]["checks"]}


class ChecksTests(SimpleTestCase):
    def setUp(self) -> None:
        self.meta = FakeMeta()
        patches = [mock.patch.object(graph, "call", self.meta), mock.patch.object(graph, "status_of", self.meta.status_of)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def run_all(self, env: Dict[str, str]) -> Dict[str, Dict[str, Any]]:
        return {name: fn(env, "") for name, fn in checks.SECTIONS.items()}

    def test_everything_set_is_ready(self):
        out = self.run_all(base_env())
        for name in ("accounts", "ads", "posts", "direct"):
            brand = out[name]["brands"][0]
            self.assertTrue(brand["ready"], f"{name}: {brand['missing']} {brand['checks']}")
            self.assertEqual(brand["missing"], [])
        self.assertEqual(out["posts"]["brands"][0]["goals"],
                         {k: {"ok": True, "why": []} for k in ("photo", "carousel", "reel", "story")})
        self.assertTrue(all(g["ok"] for g in out["ads"]["brands"][0]["goals"].values()))
        self.assertEqual(by_id(out["accounts"])["competitors"]["found"], ["legal_partners.uz"])
        self.assertEqual(by_id(out["direct"])["meta_dm_read"]["conversations"], "2")
        self.assertEqual(by_id(out["ads"])["policy"]["ok"], True)

    def test_no_brand_asks_nothing(self):
        out = self.run_all(base_env(META_BRANDS=""))
        self.assertEqual(self.meta.calls, [])
        for name in ("accounts", "ads", "posts", "direct"):
            self.assertEqual(out[name]["brands"], [], name)

    def test_every_row_names_its_brand(self):
        out = self.run_all(base_env())
        for name in ("accounts", "ads", "posts", "direct"):
            self.assertEqual((out[name]["brands"][0]["key"], out[name]["brands"][0]["brand"]), ("orient", "Orient Rent"), name)

    def test_nothing_is_written(self):
        self.run_all(base_env())
        posts = [c for c in self.meta.calls if c[0] == "POST"]
        self.assertTrue(posts)                            # the ad checks ask Meta to validate…
        for _, path, _, params in posts:                  # …and only to validate
            self.assertEqual(params.get("execution_options"), ["validate_only"], path)

    def test_no_token_says_what_is_missing(self):
        out = self.run_all(base_env(META_SYSTEM_USER_TOKEN=""))
        self.assertEqual(self.meta.calls, [])            # nothing to ask Meta with
        self.assertIn("token", out["posts"]["brands"][0]["missing"])
        self.assertFalse(out["posts"]["brands"][0]["ready"])
        self.assertEqual(out["posts"]["brands"][0]["goals"]["carousel"], {"ok": False, "why": ["token"]})
        self.assertIn("token", out["ads"]["brands"][0]["missing"])
        self.assertEqual(by_id(out["accounts"])["ig_token"]["error"], "not set")

    def test_missing_publish_permission_stops_every_format(self):
        granted = [p for p in GRANTED if p != "instagram_content_publish"]
        self.meta.over[("GET", "me/permissions")] = lambda p, t: {
            "data": [{"permission": x, "status": "granted"} for x in granted]}
        posts = checks.publish_readiness(base_env())["brands"][0]
        self.assertFalse(posts["ready"])
        self.assertEqual(posts["missing"], ["publish_permission"])
        self.assertEqual(posts["goals"]["carousel"]["why"], ["publish_permission"])

    def test_creator_account_cannot_post_a_story(self):
        env = base_env(META_BRANDS=json.dumps({"orient": {"name": "Orient Rent", "instagram": "orientrentcar", "ig_user_id": "17841400001",
                                                       "page_id": "1001001", "ig_token": "IG_TOKEN_ORIENT"}}),
                       IG_TOKEN_ORIENT=IG_TOKEN)
        self.meta.over[("GET", "me")] = lambda p, t: ({"account_type": "MEDIA_CREATOR"} if p.get("fields") == "account_type"
                                                     else {"id": "17841400001", "username": "orientrentcar"})
        posts = checks.publish_readiness(env)["brands"][0]
        self.assertEqual(posts["brand"], "Orient Rent")
        self.assertTrue(posts["ready"])
        self.assertEqual(posts["goals"]["carousel"], {"ok": True, "why": []})
        self.assertEqual(posts["goals"]["story"], {"ok": False, "why": ["account_type"]})

    def test_quota_used_up(self):
        self.meta.over[("GET", "17841400001/content_publishing_limit")] = lambda p, t: {
            "data": [{"quota_usage": 100, "config": {"quota_total": 100}}]}
        posts = checks.publish_readiness(base_env())["brands"][0]
        self.assertEqual(posts["missing"], ["quota"])

    def test_rate_limit_is_not_a_no(self):
        def limited(p, t):
            raise MetaError("(#4) Application request limit reached")
        self.meta.over[("GET", "17841400001/content_publishing_limit")] = limited
        quota = by_id(checks.publish_readiness(base_env()))["quota"]
        self.assertIsNone(quota["ok"])
        self.assertTrue(quota["limited"])

    def test_app_in_development_mode(self):
        def refused(p, t):
            raise MetaError("The ad creative was created by an app that is in development mode. It must be public")
        self.meta.over[("POST", "act_2002002/adcreatives")] = refused
        ads = checks.ads_readiness(base_env())["brands"][0]
        app = {c["id"]: c for c in ads["checks"]}["app_live"]
        self.assertFalse(app["ok"])
        self.assertIn("Live", app["fix"])
        self.assertIn("app_live", ads["missing"])
        self.assertFalse(ads["ready"])

    def test_wrong_page_and_disabled_ad_account(self):
        self.meta.over[("GET", "1001001")] = lambda p, t: {"name": "Other page",
                                                        "instagram_business_account": {"id": "999", "username": "other"}}
        self.meta.over[("GET", "act_2002002")] = lambda p, t: (
            {"business": {"id": "77"}} if p.get("fields") == "business{id}"
            else {"name": "ORIENT Ads", "account_status": 2, "currency": "USD"})
        accounts = by_id(checks.account_check(base_env()))
        self.assertFalse(accounts["page_ig"]["ok"])
        self.assertEqual(accounts["page_ig"]["linked"], "other")
        self.assertFalse(accounts["ad_account"]["ok"])
        self.assertEqual(accounts["ad_account"]["status"], "DISABLED")

    def test_lead_form_needs_the_privacy_page(self):
        ads = checks.ads_readiness(base_env(META_LEADFORM_PRIVACY_URL=""))["brands"][0]
        self.assertTrue(ads["ready"])                     # a lead form is optional
        self.assertFalse(ads["goals"]["lead_form"]["ok"])
        self.assertTrue(ads["goals"]["messages"]["ok"])

    def test_direct_company_settings(self):
        self.meta.webhook_status = 200                    # the webhook took a wrong verify token
        direct = checks.direct_readiness(base_env(META_VERIFY_TOKEN=""))["brands"][0]
        lines = {c["id"]: c for c in direct["checks"]}
        self.assertFalse(lines["verify_token"]["ok"])
        self.assertFalse(lines["webhook_url"]["ok"])
        self.assertEqual(lines["app_secret"]["app"], "Orient Rent Car app")
        self.assertFalse(direct["ready"])


class GraphClientTests(SimpleTestCase):
    def test_error_hides_the_token(self):
        def answer(method, url, params):
            return 400, json.dumps({"error": {"message": f"Bad token {params['access_token']}"}}).encode()
        with mock.patch.object(graph, "_send", answer):
            with self.assertRaises(MetaError) as caught:
                graph.call("GET", "me", MAIN_TOKEN, {})
        self.assertNotIn(MAIN_TOKEN, str(caught.exception))
        self.assertIn("***", str(caught.exception))

    def test_hosts(self):
        self.assertTrue(graph.base(IG_TOKEN, {}).startswith("https://graph.instagram.com/"))
        self.assertTrue(graph.base(MAIN_TOKEN, {"META_API_VERSION": "v24.0"}).endswith("graph.facebook.com/v24.0"))

    def test_server_errors_are_asked_again(self):
        answers = iter([(503, b"{}"), (200, b'{"id": "1"}')])
        with mock.patch.object(graph, "_send", lambda *a: next(answers)), mock.patch.object(graph.time, "sleep"):
            self.assertEqual(graph.call("GET", "me", MAIN_TOKEN, {}), {"id": "1"})


class BrandTryTests(TestCase):
    def test_typed_brand_becomes_settings(self):
        key, env = brands.tried(base_env(META_BRANDS=""), {"name": "Orient Rent", "instagram": "@orientrentcar",
                                                         "ig_user_id": "17841400001", "page_id": "1001001",
                                                         "ad_account_id": "act_2002002",
                                                         "token": {"type": "instagram", "value": IG_TOKEN}}, "uz")
        entry = json.loads(env["META_BRANDS"])[key]
        self.assertEqual(entry["ig_token"], f"IG_TOKEN_{key.upper()}")
        self.assertNotIn("ads_token", entry)                # an Instagram token cannot run ads
        self.assertEqual(env[entry["ig_token"]], IG_TOKEN)
        self.assertFalse(SavedBrand.objects.exists())       # tried, not kept

    def test_system_user_token_reads_everything(self):
        key, env = brands.tried(base_env(META_BRANDS=""), {"name": "Orient Rent", "ig_user_id": "17841400001",
                                                         "ad_account_id": "2002002",
                                                         "token": {"type": "system", "value": PAGE_TOKEN}}, "uz")
        entry = json.loads(env["META_BRANDS"])[key]
        self.assertEqual(entry["ig_token"], entry["ads_token"])
        self.assertEqual(env[entry["ig_token"]], PAGE_TOKEN)

    def test_bad_input(self):
        env = base_env(META_BRANDS="")
        with self.assertRaises(brands.BrandError):
            brands.tried(env, {"name": "X"}, "uz")                            # no account id
        with self.assertRaises(brands.BrandError):
            brands.tried(env, {"name": "X", "ig_user_id": "abc"}, "uz")
        with self.assertRaises(brands.BrandError):
            brands.tried(env, {"name": "X", "ig_user_id": "17841400001", "business_id": "biz"}, "uz")
        for token in ({"type": "SECRET_KEY"}, {"type": "instagram", "value": MAIN_TOKEN},
                      {"type": "system", "value": IG_TOKEN}, {"type": "system", "value": "short"}):
            with self.assertRaises(brands.BrandError, msg=token):
                brands.tried(env, {"name": "X", "ig_user_id": "17841400001", "token": token}, "uz")


def keep_brand(key: str, token: str = MAIN_TOKEN, **fields: Any) -> None:
    """A brand as the page keeps it: everything of it sealed."""
    row = SavedBrand(key=key)
    row.data = {**ORIENT, "token_type": "instagram" if token.startswith("IG") else "system", "token": token, **fields}
    row.save()


# what a server's .env might still hold from before: none of it is read any more
OLD_ENV = {"META_SYSTEM_USER_TOKEN": "EAAoldEnvToken0123456789", "META_APP_SECRET": "oldenvsecret0123456789",
           "META_VERIFY_TOKEN": "old-env-verify", "META_APP_ID": "999000999",
           "META_BRANDS": json.dumps({"old": {"name": "Old", "ig_user_id": "17841499999"}}),
           "META_WEBHOOK_URL": "https://example.test/api/instagram/webhook/",
           "META_LEADFORM_PRIVACY_URL": "https://example.test/privacy"}


class ViewTests(TestCase):
    def setUp(self) -> None:
        self.meta = FakeMeta()
        for p in (mock.patch.object(graph, "call", self.meta), mock.patch.object(graph, "status_of", self.meta.status_of),
                  mock.patch.dict("os.environ", OLD_ENV)):
            p.start()
            self.addCleanup(p.stop)
        keep_brand("orient")
        meta_app.store({"META_APP_SECRET": "app-secret", "META_VERIFY_TOKEN": "verify"})
        self.user = get_user_model().objects.create_user("owner", password="Long-test-pass-42", is_staff=True)
        self.client = Client(enforce_csrf_checks=True)

    def signed_in(self) -> str:
        self.client.force_login(self.user)
        return self.client.get("/api/auth/me").json()["csrf"]

    def post(self, path: str, body: Dict[str, Any], token: str):
        return self.client.post(path, json.dumps(body), content_type="application/json", HTTP_X_CSRF_TOKEN=token)

    def test_needs_sign_in(self):
        self.assertEqual(self.client.get("/api/marketing/readiness").status_code, 401)
        self.assertEqual(self.client.get("/api/marketing/brands").status_code, 401)
        self.assertEqual(self.client.get("/api/marketing/app").status_code, 401)

    def test_check_without_csrf_is_refused(self):
        self.signed_in()
        self.assertEqual(self.post("/api/marketing/readiness/check", {}, "").status_code, 403)

    def test_env_is_not_read(self):
        self.signed_in()
        page = self.client.get("/api/marketing/brands").json()
        self.assertEqual([b["key"] for b in page["brands"]], ["orient"])          # .env's META_BRANDS: not a brand
        app = self.client.get("/api/marketing/app").json()
        self.assertEqual(app["app_id"], "")                                     # .env's META_APP_ID: not read
        self.assertNotEqual(app["verify_token"], "old-env-verify")
        self.signed_in()
        report = self.post("/api/marketing/readiness/check", {}, self.client.get("/api/auth/me").json()["csrf"])
        self.assertNotIn("EAAoldEnvToken0123456789", [t for _, _, t, _ in self.meta.calls])
        self.assertNotIn("17841499999", report.content.decode())

    def test_check_is_kept_sealed_and_shown_again(self):
        token = self.signed_in()
        self.assertEqual(self.client.get("/api/marketing/readiness").json(), {"checked_at": None})
        r = self.post("/api/marketing/readiness/check", {}, token)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertTrue(data["checked_at"])
        self.assertEqual(set(data) - {"checked_at"}, {"accounts", "ads", "posts", "direct"})
        self.assertTrue(data["posts"]["brands"][0]["ready"])
        self.assertNotIn(MAIN_TOKEN, r.content.decode())
        self.assertNotIn(PAGE_TOKEN, r.content.decode())
        self.post("/api/marketing/readiness/check", {}, token)
        self.assertEqual(ReadinessReport.objects.count(), 1)  # only the last one is kept
        kept = ReadinessReport.objects.get()
        for plain in ("Orient Rent", "orientrentcar", "17841400001", "2002002"):
            self.assertNotIn(plain, kept.sealed)               # the answers are sealed too
        self.assertEqual(self.client.get("/api/marketing/readiness").json()["checked_at"], kept.data["checked_at"])

    def test_brands_page_never_shows_a_token(self):
        self.signed_in()
        r = self.client.get("/api/marketing/brands")
        page = r.json()
        self.assertEqual(page["brands"][0]["key"], "orient")
        self.assertEqual(page["brands"][0]["token"], {"type": "system", "set": True})
        self.assertEqual(page["locked"], 0)
        self.assertNotIn(MAIN_TOKEN, r.content.decode())

    def test_brand_check_and_try(self):
        token = self.signed_in()
        r = self.post("/api/marketing/brands/check", {"brand": "orient"}, token)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["posts"]["brands"][0]["brand"], "Orient Rent")
        self.assertEqual(self.post("/api/marketing/brands/check", {"brand": "nope"}, token).status_code, 404)
        tried = self.post("/api/marketing/brands/try", {"was": "orient", "name": "Orient Rent", "ig_user_id": "17841400001",
                                                        "page_id": "1001001", "ad_account_id": "2002002",
                                                        "token": {"type": "instagram", "value": IG_TOKEN}}, token)
        self.assertEqual(tried.status_code, 200)
        self.assertNotIn(IG_TOKEN, tried.content.decode())
        self.assertTrue(any(t == IG_TOKEN for _, _, t, _ in self.meta.calls))  # the typed token was the one asked
        self.assertEqual(SavedBrand.objects.get(key="orient").data["token"], MAIN_TOKEN)   # …and it was saved nowhere

    def test_brand_saved_checked_and_removed(self):
        token = self.signed_in()
        aurora = {"name": "Aurora", "instagram": "aurora_uz", "ig_user_id": "17841400001", "page_id": "1001001",
                  "business_id": "77000777", "competitors": "rival_one, rival.two",
                  "token": {"type": "instagram", "value": IG_TOKEN}}
        r = self.post("/api/marketing/brands/save", aurora, token)
        self.assertEqual(r.status_code, 200, r.content)
        key = r.json()["key"]
        self.assertRegex(key, r"^b[0-9a-f]{8}$")                # says nothing of the brand
        self.assertTrue(r.json()["added"])
        self.assertNotIn(IG_TOKEN, r.content.decode())
        row = SavedBrand.objects.get(key=key)
        for plain in (IG_TOKEN, "Aurora", "aurora_uz", "17841400001", "1001001", "77000777", "rival_one"):
            self.assertNotIn(plain, row.sealed)                 # all of it sealed, nothing as typed
        self.assertEqual((row.data["token"], row.data["business_id"]), (IG_TOKEN, "77000777"))

        page = self.client.get("/api/marketing/brands")
        self.assertNotIn(IG_TOKEN, page.content.decode())
        shown = {b["key"]: b for b in page.json()["brands"]}[key]
        self.assertEqual(shown["token"], {"type": "instagram", "set": True})
        self.assertEqual((shown["competitors"], shown["business_id"]), (["rival_one", "rival.two"], "77000777"))

        checked = self.post("/api/marketing/brands/check", {"brand": key}, token)
        self.assertEqual(checked.json()["posts"]["brands"][0]["key"], key)
        self.assertTrue(any(t == IG_TOKEN for _, _, t, _ in self.meta.calls))   # read with its own token
        report = self.post("/api/marketing/readiness/check", {}, token).json()
        self.assertEqual({b["key"] for b in report["posts"]["brands"]}, {"orient", key})

        kept = self.post("/api/marketing/brands/save", {**aurora, "was": key, "token": {"type": "instagram"}}, token)
        self.assertEqual((kept.status_code, kept.json()["added"]), (200, False))
        self.assertEqual(SavedBrand.objects.get(key=key).data["token"], IG_TOKEN)   # left empty: the saved one stays

        changed = self.post("/api/marketing/brands/save", {**aurora, "was": key, "name": "Aurora Law",
                                                           "token": {"type": "system", "value": PAGE_TOKEN}}, token)
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(SavedBrand.objects.get(key=key).data["token"], PAGE_TOKEN)  # the old one: gone
        shown = {b["key"]: b for b in self.client.get("/api/marketing/brands").json()["brands"]}[key]
        self.assertEqual((shown["name"], shown["token"]), ("Aurora Law", {"type": "system", "set": True}))
        switched = self.post("/api/marketing/brands/save", {**aurora, "was": key, "token": {"type": "instagram"}}, token)
        self.assertEqual(switched.status_code, 200)
        self.assertNotIn("token", SavedBrand.objects.get(key=key).data)            # another type, none typed: unset

        kept_check = self.client.get("/api/marketing/readiness").json()
        self.assertEqual({b["key"] for b in kept_check["posts"]["brands"]}, {"orient"})   # changed: its old rows went

        self.assertEqual(self.post("/api/marketing/brands/remove", {"key": key}, token).status_code, 200)
        self.assertEqual(list(SavedBrand.objects.values_list("key", flat=True)), ["orient"])
        self.assertEqual(self.post("/api/marketing/brands/remove", {"key": "nope"}, token).status_code, 404)
        self.assertEqual(self.post("/api/marketing/brands/save", {"name": "X"}, token).status_code, 400)

    def test_another_key_opens_nothing(self):
        token = self.signed_in()
        self.post("/api/marketing/readiness/check", {}, token)
        other = Fernet(Fernet.generate_key())               # as if FIELD_ENCRYPTION_KEY had changed
        with mock.patch.object(vault, "_fernet", lambda: other):
            page = self.client.get("/api/marketing/brands").json()
            self.assertEqual((page["brands"], page["locked"]), ([], 1))
            self.assertEqual(self.client.get("/api/marketing/readiness").json(), {"checked_at": None})
            self.assertFalse(self.client.get("/api/marketing/app").json()["secret_set"])


class EncryptionKeyTests(SimpleTestCase):
    def test_the_env_key_is_the_one_used(self):
        key = Fernet.generate_key().decode()
        with override_settings(FIELD_ENCRYPTION_KEY=key):
            sealed = vault.seal("17841400001")
            self.assertEqual(Fernet(key.encode()).decrypt(sealed.encode()), b"17841400001")
            self.assertEqual(vault.unseal_json(vault.seal_json({"a": [1]})), {"a": [1]})
        with override_settings(FIELD_ENCRYPTION_KEY=Fernet.generate_key().decode()):
            self.assertIsNone(vault.unseal(sealed))          # another key: does not open

    def test_a_key_that_is_not_fernet_stops_the_server(self):
        with override_settings(FIELD_ENCRYPTION_KEY="not-a-key"):
            ids = [e.id for e in django_checks.run_checks(tags=[django_checks.Tags.security])]
        self.assertIn("marketing.E001", ids)


class MetaAppTests(TestCase):
    """Marketing → Connections → Meta app: the app's keys sealed in the database, the webhook working with them, and
    the webhook connected to Meta from the page."""

    def setUp(self) -> None:
        self.meta = FakeMeta()
        for p in (mock.patch.object(graph, "call", self.meta), mock.patch.object(graph, "status_of", self.meta.status_of),
                  mock.patch.dict("os.environ", OLD_ENV)):
            p.start()
            self.addCleanup(p.stop)
        keep_brand("orient")
        self.user = get_user_model().objects.create_user("owner", password="Long-test-pass-42", is_staff=True)
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)
        self.csrf = self.client.get("/api/auth/me").json()["csrf"]

    def post(self, path: str, body: Dict[str, Any]):
        return self.client.post(path, json.dumps(body), content_type="application/json", HTTP_X_CSRF_TOKEN=self.csrf)

    def test_keys_are_sealed_and_never_shown(self):
        self.assertEqual(self.post("/api/marketing/app/save", {"app_id": "abc"}).status_code, 400)
        self.assertEqual(self.post("/api/marketing/app/save", {"app_secret": "0123456789abcdef0123456789abcdef"}).status_code,
                         400)                                         # no App ID anywhere (.env's is not read)
        r = self.post("/api/marketing/app/save", {"app_id": "555000111", "app_secret": "app-secret"})
        self.assertEqual(r.status_code, 400)                          # a secret is letters and digits
        r = self.post("/api/marketing/app/save", {"app_id": "555000111", "app_secret": "appsecret0123456789"})
        self.assertEqual(r.status_code, 200, r.content)
        page = r.json()
        self.assertEqual((page["app_id"], page["secret_set"]), ("555000111", True))
        self.assertGreaterEqual(len(page["verify_token"]), 24)       # none given: one was made
        self.assertNotIn("appsecret0123456789", r.content.decode())
        self.assertNotIn("appsecret0123456789", self.client.get("/api/marketing/app").content.decode())
        for name, plain in (("META_APP_SECRET", "appsecret0123456789"), ("META_APP_ID", "555000111"),
                            ("META_VERIFY_TOKEN", page["verify_token"])):
            self.assertNotIn(plain, AppKey.objects.get(name=name).sealed)

        kept = self.post("/api/marketing/app/save", {"app_id": "555000111", "verify_token": "my-own-verify-word"}).json()
        self.assertEqual(kept["verify_token"], "my-own-verify-word")
        self.assertTrue(kept["secret_set"])                          # left empty: kept

        brand = {"name": "Aurora", "ig_user_id": "17841400001", "token": {"type": "instagram", "value": IG_TOKEN}}
        key = self.post("/api/marketing/brands/save", brand).json()["key"]
        self.post("/api/marketing/brands/remove", {"key": key})
        self.assertEqual(set(AppKey.objects.values_list("name", flat=True)),
                         {"META_APP_ID", "META_APP_SECRET", "META_VERIFY_TOKEN"})   # a brand's removal leaves them

    def test_the_webhook_works_with_the_saved_keys(self):
        url = "/api/instagram/webhook/"
        self.assertEqual(self.client.get(url, {"hub.mode": "subscribe", "hub.verify_token": "old-env-verify",
                                               "hub.challenge": "1"}).status_code, 403)     # .env's: not read
        self.post("/api/marketing/app/save", {"app_id": "555000111", "app_secret": "appsecret0123456789",
                                              "verify_token": "my-own-verify-word"})
        ok = self.client.get(url, {"hub.mode": "subscribe", "hub.verify_token": "my-own-verify-word", "hub.challenge": "42"})
        self.assertEqual((ok.status_code, ok.content), (200, b"42"))
        self.assertEqual(self.client.get(url, {"hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "1"})
                         .status_code, 403)
        import hashlib
        import hmac
        body = json.dumps({"object": "instagram", "entry": []}).encode()
        signed = "sha256=" + hmac.new(b"appsecret0123456789", body, hashlib.sha256).hexdigest()
        r = self.client.post(url, data=body, content_type="application/json", HTTP_X_HUB_SIGNATURE_256=signed)
        self.assertEqual(r.status_code, 200)
        wrong = "sha256=" + hmac.new(b"oldenvsecret0123456789", body, hashlib.sha256).hexdigest()
        self.assertEqual(self.client.post(url, data=body, content_type="application/json",
                                          HTTP_X_HUB_SIGNATURE_256=wrong).status_code, 403)
        self.assertEqual(self.client.get("/api/marketing/app").json()["received"]["events"], 1)

    def test_check_asks_meta_for_the_pair(self):
        self.post("/api/marketing/app/save", {"app_id": "555000111", "app_secret": "appsecret0123456789"})
        self.meta.over[("GET", "oauth/access_token")] = lambda p, t: (
            {"access_token": "555000111|apptoken"} if (p["client_id"], p["client_secret"]) == ("555000111", "appsecret0123456789")
            else (_ for _ in ()).throw(MetaError("Error validating client secret.")))
        self.meta.over[("GET", "555000111")] = lambda p, t: {"name": "Orient Rent Car app"}
        r = self.post("/api/marketing/app/check", {})
        lines = {c["id"]: c for c in r.json()["checks"]}
        self.assertEqual((lines["app_secret"]["ok"], lines["app_secret"]["app"]), (True, "Orient Rent Car app"))
        self.assertTrue(lines["verify_token"]["ok"])
        self.assertNotIn("apptoken", r.content.decode())
        self.post("/api/marketing/app/save", {"app_id": "555000111", "app_secret": "wrongsecret0123456789"})
        lines = {c["id"]: c for c in self.post("/api/marketing/app/check", {}).json()["checks"]}
        self.assertFalse(lines["app_secret"]["ok"])

    def test_connect_writes_the_webhook_and_subscribes_every_brand(self):
        self.assertEqual(self.post("/api/marketing/app/connect", {}).status_code, 409)       # nothing saved yet
        self.post("/api/marketing/app/save", {"app_id": "555000111", "app_secret": "appsecret0123456789",
                                              "verify_token": "my-own-verify-word"})
        self.post("/api/marketing/brands/save", {"name": "Aurora", "ig_user_id": "17841400001",
                                                 "token": {"type": "instagram", "value": IG_TOKEN}})
        self.meta.over[("GET", "oauth/access_token")] = lambda p, t: {"access_token": "555000111|apptoken"}
        written: List[Tuple[str, Optional[str], Dict[str, Any]]] = []
        for path in ("555000111/subscriptions", "1001001/subscribed_apps", "17841400001/subscribed_apps"):
            self.meta.over[("POST", path)] = lambda p, t, path=path: written.append((path, t, p)) or {"success": True}
        r = self.post("/api/marketing/app/connect", {})
        self.assertEqual(r.status_code, 200, r.content)
        done = r.json()
        self.assertTrue(done["app"]["ok"])
        self.assertEqual({b["brand"]: b["ok"] for b in done["brands"]}, {"Orient Rent": True, "Aurora": True})
        app_call = [w for w in written if w[0] == "555000111/subscriptions" and w[2]["object"] == "instagram"][0]
        self.assertEqual(app_call[1], "555000111|apptoken")
        self.assertEqual(app_call[2]["object"], "instagram")
        self.assertEqual(app_call[2]["verify_token"], "my-own-verify-word")
        self.assertTrue(app_call[2]["callback_url"].endswith("/api/instagram/webhook/"))
        self.assertIn("messages", app_call[2]["fields"])
        self.assertIn(("1001001/subscribed_apps", PAGE_TOKEN, {"subscribed_fields": "messages"}), written)    # orient: its page
        self.assertIn(("17841400001/subscribed_apps", IG_TOKEN, {"subscribed_fields": "messages"}), written)  # aurora: IG
        self.assertIn(("17841400001/subscribed_apps", IG_TOKEN, {"subscribed_fields": "messages,comments"}), written)
        self.assertIn("comments", app_call[2]["fields"])                                    # comments under posts too
        page_call = [w for w in written if w[0] == "555000111/subscriptions" and w[2]["object"] == "page"][0]
        self.assertEqual((page_call[2]["fields"], page_call[2]["callback_url"]), ("leadgen", app_call[2]["callback_url"]))
        self.assertIn(("1001001/subscribed_apps", PAGE_TOKEN, {"subscribed_fields": "messages,leadgen"}), written)
        self.assertTrue(next(b for b in done["brands"] if b["brand"] == "Orient Rent")["leads"])
        self.assertTrue(next(b for b in done["brands"] if b["brand"] == "Aurora")["comments"])
        self.assertNotIn("apptoken", r.content.decode())
        self.assertNotIn(PAGE_TOKEN, r.content.decode())
