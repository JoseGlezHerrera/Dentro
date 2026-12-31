"""Where Vercel looks for the app. Anywhere else: uvicorn --factory dentro_api.main:create_app"""

from fastapi.responses import RedirectResponse

from dentro_api.main import create_app
from dentro_api.problems import Problem

app = create_app()


@app.get("/{address:path}")
def nowhere(address: str) -> RedirectResponse:
    """Pages are served before asking here, so this address is none of them. The app would go home too."""
    if address.startswith("api/") or "." in address:
        raise Problem(404, "not_found")
    return RedirectResponse("/")
