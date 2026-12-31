"""Where Vercel looks for the app. Anywhere else: uvicorn --factory dentro_api.door:Door"""

from dentro_api.door import Door

app = Door("dentro_api.vercel:create_app")
