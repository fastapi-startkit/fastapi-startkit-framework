# Changelog

## Unreleased

### Changed

- `Agent.max_steps` is now enforced by `prompt()` and `stream()`. After the model calls tools, their results are sent back to the model, and the turn continues until the model replies without calling a tool or `max_steps` model calls have been made. In a stream, each model call is its own step (`start-step`/`finish-step` in the Vercel protocol). The default is now `1`, which keeps the previous single-call behaviour; set `@max_steps(n)` to opt in.

  With `max_steps` above 1, a tool that raises, an unknown tool name, or a tool call with malformed arguments is sent back to the model as a `ToolMessage` with `status="error"`, so the model can recover instead of the turn aborting. An unexpected exception reaches the model, and any stream, only as `Error: tool 'name' failed.`; its details are logged. Raise `ToolException` to give the model a specific message. With the default of 1, these still raise as before. A turn that hits the cap right after a tool call ends on that tool's output, with no final model reply. `timeout` is still the HTTP timeout for each model request.

- **Breaking:** the MCP `Server.router()` rejects requests without an `id` unless the method is a `notifications/*` notification. They answer 400 with `-32600` and are not dispatched, so an id-less `tools/call` no longer runs the tool. Send an `id` on every request.

- **Breaking:** an MCP tool whose `schema()` is a `FormRequest` now receives the validated instance in `handle`, not a JSON dump. Enums, dates, `model_fields_set` and request methods survive, and nothing is parsed twice. Read fields as attributes (`arguments.title`), or call `arguments.model_dump(mode="json", exclude_unset=True)` for the old dict. Tools without a `FormRequest` schema still receive the raw arguments. `Tool.handle` is typed `arguments: Any`.

- `fastapi_startkit.mcp.JsonRpcRequest` is renamed to `MCPRequest`. Use `from fastapi_startkit.mcp import MCPRequest`; the behaviour is unchanged.

- `fastapi_startkit.logging.Logger` is renamed to `Log`. Use `from fastapi_startkit.logging import Log`; the behaviour is unchanged.

### Deprecated

- `JsonRpcRequest` in `fastapi_startkit.mcp` and `fastapi_startkit.mcp.request`. Importing it emits a `DeprecationWarning` and returns `MCPRequest`, so existing code and subclasses keep working. It will be removed in a future major release.
- `Logger` in `fastapi_startkit.logging` and `fastapi_startkit.logging.logger`. Importing it emits a `DeprecationWarning` and returns `Log`, so existing code, subclasses and `isinstance` checks keep working. It will be removed in a future major release.

### Fixed

- The MCP `Server.router()` answers malformed JSON with 400 and `-32700`, and a batch or a body without `method` with 400 and `-32600`, instead of 500.
- `PUT`, `PATCH`, `DELETE`, `HEAD` and `OPTIONS` on the MCP router answer 405 with `Allow: POST` after the dependencies passed to `include_router` run, so authentication covers every verb.
- The Slack log driver posts straight to `chat.postMessage` instead of resolving the channel through the retired `channels.list`, which made every Slack log raise `KeyError: 'channels'`. `channel` accepts a name such as `#alerts` or a channel id.
- Slack logging no longer raises from the level methods. Request errors, `ok: false` responses and non-JSON bodies are written to stderr, so the exception handler still renders the original exception and stack channels keep writing to later channels. A missing token skips the request, and a 429 pauses sending until `Retry-After` has passed.

### Removed

- `LogSlackDriver.find_channel`. It depended on `channels.list` and always raised `KeyError`. Use `LogSlackDriver.post` for a call that raises `SlackApiError` on failure.
