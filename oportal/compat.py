"""Portal called devices viewers up to 0.6. Keep agents and scripts that still do working."""

import re

from fastapi.responses import JSONResponse
from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware

# Everything else works on one device. A dropped tag would reach the screen shared by every device.
TAG_TOOLS = {"get_portal", "set_portal", "set_portal_state"}
NO_TAG = "This works on one device. Use device instead of tag"


class OldPaths:
    """Accept ?viewer= and /admin/viewers. A dropped name would send a screen to every device."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path, query = scope["path"], scope.get("query_string", b"")
            if re.match(r"/admin/viewers(/|$)", path):
                path = path.replace("viewers", "devices", 1)
                scope = {**scope, "path": path, "raw_path": path.encode()}
            elif re.match(r"/portal(/|$)", path) and not re.search(rb"(^|&)device=", query):
                scope = {**scope, "query_string": re.sub(rb"(^|&)viewer=", rb"\1device=", query)}
            if re.match(r"/portal/(?!state$)", path) and re.search(rb"(^|&)tag=", query):
                return await JSONResponse({"detail": NO_TAG}, 422)(scope, receive, send)
            if path == "/portal" and scope["method"] == "POST" and re.search(rb"(^|&)tag=", query):
                return await JSONResponse({"detail": "Send tag in the JSON body"}, 422)(scope, receive, send)
        await self.app(scope, receive, send)


class OldArguments(Middleware):
    """The same for MCP tools."""

    async def on_call_tool(self, context, call_next):
        arguments = context.message.arguments or {}
        if "tag" in arguments and context.message.name not in TAG_TOOLS:
            raise ToolError(NO_TAG)
        if "viewer" in arguments:
            arguments = {**arguments}
            old = arguments.pop("viewer")
            arguments.setdefault("device", old)
            context = context.copy(message=context.message.model_copy(update={"arguments": arguments}))
        return await call_next(context)
