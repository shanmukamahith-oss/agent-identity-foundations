"""A2A service with discovery metadata generated from the selected ADK agent."""
from contextlib import asynccontextmanager
import os
from urllib.parse import urlsplit

from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from google.adk.a2a.executor.a2a_agent_executor import A2aAgentExecutor
from google.adk.a2a.utils.agent_card_builder import AgentCardBuilder
from google.adk.runners import InMemoryRunner
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
import uvicorn


def create_app(kind: str, base_url: str) -> Starlette:
    if kind == "github":
        from github_agent import root_agent
        path = "/a2a/agent"
    elif kind == "salesforce":
        from salesforce_agent import root_agent
        path = "/a2a/app"
    else:
        raise ValueError("AGENT must be github or salesforce")
    target = urlsplit(base_url)
    if not target.hostname or target.query or target.fragment or target.username or target.password:
        raise ValueError("Supply the public URL prefix of the authenticated service")
    if target.scheme != "https" and not (target.scheme == "http" and target.hostname in ("127.0.0.1", "localhost")):
        raise ValueError("Use HTTPS outside local development")

    async def health(request):
        return JSONResponse({"status": "ready", "agent": root_agent.name})

    @asynccontextmanager
    async def lifespan(server):
        runner = InMemoryRunner(agent=root_agent, app_name=root_agent.name)
        # Metadata discovery must work before the first authenticated tool call.
        public_profile = root_agent.model_copy(update={"tools": [], "instruction": ""})
        card = await AgentCardBuilder(agent=public_profile, rpc_url=base_url.rstrip("/") + path,
                                      agent_version="0.1.0").build()
        handler = DefaultRequestHandler(
            agent_executor=A2aAgentExecutor(runner=runner), task_store=InMemoryTaskStore()
        )
        service = A2AStarletteApplication(agent_card=card, http_handler=handler)
        service.add_routes_to_app(
            server, rpc_url=path, agent_card_url=path + "/.well-known/agent-card.json",
            extended_agent_card_url=path + "/agent/authenticatedExtendedCard",
        )
        try:
            yield
        finally:
            await runner.close()

    return Starlette(lifespan=lifespan, routes=[Route("/", health), Route("/health", health)])


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    app = create_app(os.getenv("AGENT", "github"), os.getenv("SERVICE_BASE_URL", f"http://localhost:{port}"))
    uvicorn.run(app, host=os.getenv("BIND_HOST", "127.0.0.1"), port=port)
