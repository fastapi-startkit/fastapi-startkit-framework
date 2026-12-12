from fastapi import Depends
from fastapi_startkit.support import Provider
from fastapi_startkit_auth import (
    AuthenticationException,
    InvalidTokenException,
    MissingScopeException,
)

from app.commands.create_client import CreateClientCommand
from app.mcp.auth import authorize_tool_call, protected_resource_router
from app.mcp.exceptions import (
    McpOAuthExceptionHandler,
    McpServerException,
    McpServerExceptionHandler,
)
from app.mcp.server import NotesServer
from config.mcp import McpConfig


class McpServiceProvider(Provider):
    def boot(self) -> None:
        config: McpConfig = self._config
        scopes = list(self.app.make("auth_manager").oauth2_config.scopes)
        server = NotesServer()

        self.app.include_router(protected_resource_router(config, scopes))
        self.app.include_router(
            server.router(config.path),
            dependencies=[Depends(authorize_tool_call(server))],
        )

        handler = McpOAuthExceptionHandler(config)
        for exception in (
            AuthenticationException,
            InvalidTokenException,
            MissingScopeException,
        ):
            self.app.add_exception_handler(exception, handler)
        self.app.add_exception_handler(McpServerException, McpServerExceptionHandler())
        self.commands([CreateClientCommand])
