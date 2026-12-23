"""Print the OpenAPI schema; the frontend generates its typed client from it."""

import json
import sys

from .main import app

if __name__ == "__main__":
    json.dump(app.openapi(), sys.stdout, ensure_ascii=False, indent=1, sort_keys=True)
