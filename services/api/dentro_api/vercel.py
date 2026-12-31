"""What Vercel has to know, with the same headers the API uses:  python -m dentro_api.vercel > vercel.json"""

import json
import os
from typing import Any

from .main import FOR_EVER, page_headers


def configuration(files: str) -> dict[str, Any]:
    """`files` is the storage's address. The pages never go through the API there, so their headers go here."""

    def headers(where: str, values: dict[str, str]) -> dict[str, Any]:
        return {"source": where, "headers": [{"key": name, "value": value} for name, value in values.items()]}

    return {
        "$schema": "https://openapi.vercel.sh/vercel.json",
        "framework": "fastapi",
        "regions": ["fra1"],  # Frankfurt, next to the database and inside the European Union
        "functions": {"index.py": {"maxDuration": 30}},
        "headers": [
            headers("/(.*)", page_headers(files)),
            headers("/assets/(.*)", {"Cache-Control": FOR_EVER}),
            headers("/e/assets/(.*)", {"Cache-Control": FOR_EVER}),
        ],
    }


if __name__ == "__main__":
    print(json.dumps(configuration(os.environ["DENTRO_S3_ENDPOINT"]), indent=2))
