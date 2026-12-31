"""The product's API with one difference: you choose who you are.

"Viewing as" needs no passwords, so this is a separate app rather than a switch
inside backend.main: the production app contains no way to skip sign-in. Only
the sample company's people are accepted.
"""

from pathlib import Path
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend import main
from backend.auth.models import User
from backend.auth.services import get_current_user
from backend.core.database import get_db
from backend.demo import company

PEOPLE_IDS = {p.id for p in company.PEOPLE}


def viewing_as(x_user_id: UUID | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    user = db.get(User, x_user_id) if x_user_id in PEOPLE_IDS else None
    if user is None:
        raise HTTPException(401, "Choose a person from the sample company")
    return user


def guide() -> dict:
    return {
        "workspace_id": company.WORKSPACE_ID,
        "conversation_id": company.CONVERSATION_ID,
        "people": [{"id": p.id, "name": p.name, "team": p.team} for p in company.PEOPLE],
        "steps": [
            {
                "title": step.title,
                "person_id": company.person(step.person).id,
                "prompt": step.prompt,
                "output": step.output,
                "shared": step.shared,
                "view": step.view,
                "look_for": step.look_for,
            }
            for step in company.STEPS
        ],
    }


class SinglePageApp(StaticFiles):
    """Unknown paths are React routes, except under /api where they are errors."""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or path.split("/")[0] == "api":
                raise
            return await super().get_response("index.html", scope)


def create_app(web_dir: Path | None = None) -> FastAPI:
    app = FastAPI(title="Honne demo", lifespan=main.lifespan)
    for router in (
        main.auth_router,
        main.knowledge_router,
        main.agents_router,
        main.workspaces_router,
        main.agent_tools_router,
    ):
        app.include_router(router)
    app.dependency_overrides[get_current_user] = viewing_as
    app.get("/api/demo")(guide)
    app.get("/health")(main.health_check)
    if web_dir and web_dir.is_dir():
        app.mount("/", SinglePageApp(directory=web_dir, html=True))
    return app
