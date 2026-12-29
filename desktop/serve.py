"""Migrates the database and serves ORBIT until the program that started it closes the pipe, also when it crashes."""

import sys
import threading

import uvicorn
from alembic import command
from alembic.config import Config

command.upgrade(Config("alembic.ini"), "head")
server = uvicorn.Server(
    uvicorn.Config("orbit.main:app", host="127.0.0.1", port=int(sys.argv[1]), log_level="warning", timeout_graceful_shutdown=2)
)


def wait_for_the_end() -> None:
    while sys.stdin.buffer.read(1):
        pass
    server.should_exit = True


threading.Thread(target=wait_for_the_end, daemon=True).start()
server.run()
