"""What Vercel runs. See vercel.json and docs/GO_LIVE.md."""

from backend.api.server import make_app

app = make_app()
