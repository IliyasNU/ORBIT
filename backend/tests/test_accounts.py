from conftest import NOW, Api, signup

from orbit.core.config import settings
from orbit.main import app


def test_register_login_logout(api):
    me = api.get_("/api/me")
    assert me["email"] == "aidana@example.com" and me["preferences"]["locale"] == "ru"
    api.post_("/api/auth/logout")
    assert api.get("/api/me").status_code == 401
    assert api.post("/api/auth/login", json={"email": "aidana@example.com", "password": "nope"}).status_code == 401
    api.post_("/api/auth/login", {"email": "AIDANA@example.com", "password": "correct horse battery"})
    assert api.get_("/api/me")["name"] == "Айдана"


def test_first_account_closes_signup(monkeypatch):
    monkeypatch.setattr(settings(), "signup", "first")
    fresh = Api(app).at(NOW)
    assert fresh.get_("/api/setup") == {"signup": True, "first_run": True}
    signup("first@example.com")
    assert fresh.get_("/api/setup") == {"signup": False, "first_run": False}
    r = fresh.post("/api/auth/register", json={"email": "b@example.com", "password": "long enough"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "signup_closed"


def test_preferences_merge_and_validate(api):
    p = api.patch_("/api/me/preferences", {"planning": {"max_focus_min": 200, "windows": {"6": []}}})
    assert p["planning"]["max_focus_min"] == 200
    assert p["planning"]["windows"]["6"] == [] and p["planning"]["windows"]["1"]
    assert p["planning"]["block_min"] == 60, "untouched keys survive a partial update"
    bad = api.patch("/api/me/preferences", json={"planning": {"max_focus_min": 5000}})
    assert bad.status_code == 422
    assert api.get_("/api/me")["preferences"]["planning"]["max_focus_min"] == 200


def test_secret_key_is_write_only(api):
    out = api.patch_("/api/me", {"llm_api_key": "sk-very-secret"})
    assert out["has_llm_key"] is True and "sk-very-secret" not in str(out)
    assert api.patch_("/api/me", {"llm_api_key": ""})["has_llm_key"] is False


def test_password_change_ends_other_sessions(api):
    other = Api(app).at(NOW)
    other.post_("/api/auth/login", {"email": "aidana@example.com", "password": "correct horse battery"})
    assert len(api.get_("/api/me/sessions")) == 2
    api.post_("/api/me/password", {"current": "correct horse battery", "new": "another long phrase"})
    assert other.get("/api/me").status_code == 401
    assert api.get("/api/me").status_code == 200


def test_login_is_rate_limited():
    signup("aidana@example.com")
    c = Api(app).at(NOW)
    codes = [c.post("/api/auth/login", json={"email": "aidana@example.com", "password": "x"}).status_code for _ in range(10)]
    assert codes[-1] == 429


def test_cross_origin_writes_are_rejected(api):
    r = api.patch("/api/me", json={"name": "Hacked"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert api.get_("/api/me")["name"] == "Айдана"
