"""python -m backend.demo: migrate, load the sample company, serve it."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    if os.getenv("RENDER"):
        sys.exit("The demo has no sign-in. Never deploy it.")
    if sys.platform == "win32":  # psycopg's async pool needs a selector loop
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    from backend.core.config import settings

    if not settings.LANGCHAIN_API_KEY_GEMINI:
        sys.exit(
            "Add your Gemini API key first: LANGCHAIN_API_KEY_GEMINI=... in .env "
            "(create one at https://aistudio.google.com/apikey)"
        )
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, check=True)

    import uvicorn

    from backend.core.database import SessionLocal
    from backend.demo.app import create_app
    from backend.demo.seed import seed
    from backend.knowledge.embedder import GeminiEmbedder

    with SessionLocal() as db:
        asyncio.run(seed(db, GeminiEmbedder()))

    host, port = os.getenv("DEMO_HOST", "127.0.0.1"), int(os.getenv("DEMO_PORT", "8080"))
    print(f"\nHonne is ready: http://localhost:{port}\n", flush=True)
    loop = "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto"
    uvicorn.run(
        create_app(Path(os.getenv("DEMO_WEB_DIR", ROOT / "frontend" / "dist"))), host=host, port=port, loop=loop
    )


if __name__ == "__main__":
    main()
