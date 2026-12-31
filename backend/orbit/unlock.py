"""For the owner of the server, when the phone and the recovery codes are both gone:

docker compose exec orbit python -m orbit.unlock you@example.com

Switches the second step of signing in off. The password stays.
"""

from __future__ import annotations

import sys

from sqlalchemy import select

from orbit.core.db import SessionLocal
from orbit.modules import models  # noqa: F401
from orbit.modules.accounts.models import User
from orbit.modules.accounts.two_factor import switch_off


def unlock(email: str) -> bool:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.strip().lower()))
        if user is None:
            return False
        switch_off(user)
        db.commit()
        return True


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m orbit.unlock you@example.com")
    if not unlock(sys.argv[1]):
        sys.exit("There is no account with this email")
    print("The password alone is enough to sign in now")
