"""The optional second step of signing in."""

import subprocess
import sys
from datetime import datetime, timedelta

from conftest import NOW, Api
from sqlalchemy import select

from orbit.main import app
from orbit.modules.accounts.models import User
from orbit.modules.accounts.two_factor import STEP_S, at_step

WHO = {"email": "aidana@example.com", "password": "correct horse battery"}
PASSWORD = {"password": WHO["password"]}


def later(seconds: int) -> str:
    return (datetime.fromisoformat(NOW) + timedelta(seconds=seconds)).isoformat()


def code(secret: str, seconds: int = 0) -> str:
    return at_step(secret, int(datetime.fromisoformat(later(seconds)).timestamp()) // STEP_S)


def switched_on(api) -> tuple[str, list[str]]:
    secret = api.post_("/api/me/two-factor", PASSWORD)["secret"]
    return secret, api.post_("/api/me/two-factor/confirm", {"code": code(secret)})["codes"]


def sign_in(code: str | None = None, seconds: int = 0):
    return Api(app).at(later(seconds)).post("/api/auth/login", json={**WHO, "code": code})


def error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def test_codes_are_those_of_the_standard():
    # RFC 6238, appendix B, the last six of its eight digits
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    known = {
        59: "287082",
        1111111109: "081804",
        1111111111: "050471",
        1234567890: "005924",
        2000000000: "279037",
        20000000000: "353130",
    }
    assert {at: at_step(secret, at // 30) for at in known} == known


def test_without_it_nothing_changes(api):
    assert api.get_("/api/me")["two_factor"] is False
    assert sign_in().status_code == 200


def test_it_is_on_only_after_the_first_code(api):
    assert error(api.post("/api/me/two-factor", json={"password": "nope"})) == (400, "bad_credentials")
    begun = api.post_("/api/me/two-factor", PASSWORD)
    assert begun["uri"].startswith("otpauth://totp/ORBIT%3Aaidana%40example.com?secret=" + begun["secret"])
    assert sign_in().status_code == 200, "an app that was never tried must not lock anybody out"
    wrong = "000000" if code(begun["secret"]) != "000000" else "111111"
    assert error(api.post("/api/me/two-factor/confirm", json={"code": wrong})) == (400, "bad_code")
    assert api.get_("/api/me")["two_factor"] is False
    assert len(api.post_("/api/me/two-factor/confirm", {"code": code(begun["secret"])})["codes"]) == 10
    me = api.get_("/api/me")
    assert me["two_factor"] is True and me["recovery_codes_left"] == 10
    assert error(api.post("/api/me/two-factor", json=PASSWORD)) == (409, "two_factor_on"), (
        "a new secret would replace the one in use"
    )


def test_signing_in_takes_a_fresh_code(api):
    secret, _ = switched_on(api)
    assert error(sign_in()) == (401, "code_needed")
    assert error(Api(app).at(NOW).post("/api/auth/login", json={**WHO, "password": "nope"})) == (
        401,
        "bad_credentials",
    ), "a stranger learns nothing"
    assert error(sign_in(code(secret))) == (401, "bad_code"), "the code that switched it on is spent"
    assert sign_in(f"{code(secret, 60)[:3]} {code(secret, 60)[3:]}", 60).status_code == 200
    assert error(sign_in(code(secret, 60), 60)) == (401, "bad_code"), "nobody can use it a second time"
    assert sign_in(code(secret, 120), 145).status_code == 200, "typed a moment too late"
    assert error(sign_in(code(secret, 180), 300)) == (401, "bad_code")


def test_recovery_codes_work_once(api):
    _, codes = switched_on(api)
    assert sign_in(codes[0].upper().replace("-", " ")).status_code == 200
    assert error(sign_in(codes[0])) == (401, "bad_code")
    assert sign_in(codes[1]).status_code == 200
    assert api.get_("/api/me")["recovery_codes_left"] == 8


def test_guessing_ends_soon(api):
    switched_on(api)
    tries = [sign_in(f"{n:06}").status_code for n in range(12)]
    assert tries[-1] == 429 and 200 not in tries


def test_switching_off_takes_password_and_code(api):
    _, codes = switched_on(api)
    assert error(api.post("/api/me/two-factor/off", json={"password": "nope", "code": codes[0]})) == (
        400,
        "bad_credentials",
    )
    assert error(api.post("/api/me/two-factor/off", json={**PASSWORD, "code": "x"})) == (400, "bad_code")
    api.post_("/api/me/two-factor/off", {**PASSWORD, "code": codes[0]})
    assert api.get_("/api/me")["two_factor"] is False
    assert sign_in().status_code == 200


def test_secrets_stay_on_the_server(api, db):
    secret, codes = switched_on(api)
    user = db.scalar(select(User))
    assert secret not in user.totp_secret_enc
    assert not {c.replace("-", "") for c in codes} & set(user.recovery_codes)
    assert "totp" not in str(api.get_("/api/me"))


def test_the_owner_of_the_server_can_open_a_locked_account(api):
    switched_on(api)
    run = [sys.executable, "-m", "orbit.unlock"]
    assert subprocess.run([*run, "nobody@example.com"], capture_output=True).returncode == 1
    done = subprocess.run([*run, "Aidana@example.com"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert sign_in().status_code == 200
