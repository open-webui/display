import json
import os
import secrets
import tomllib
from importlib.metadata import version
from pathlib import Path

import click
import uvicorn


mcp_option = click.option(
    "--no-mcp", "mcp_enabled", flag_value=False, default=True, help="Serve the viewer and REST API without MCP."
)


def server_options(command):
    command = click.option("--no-persist", is_flag=True, help="Keep screens, live data and history in memory only.")(command)
    command = click.option("--isolated", is_flag=True, help="Ignore system and user configuration.")(command)
    command = click.option("--cwd", type=click.Path(exists=True, file_okay=False, path_type=Path),
                           help="Working directory for portal.key and data/.")(command)
    command = click.option("--config", type=click.Path(exists=True, dir_okay=False, path_type=Path),
                           help="Use this TOML file instead of the user config.")(command)
    command = click.option("--admin-api-key", help="Optional server admin API key (or set PORTAL_ADMIN_API_KEY).")(command)
    command = click.option("--api-key", help="API key (PORTAL_API_KEY). Optional on servers with an admin key.")(command)
    command = click.option("--port", type=click.IntRange(0, 65535), help="Bind port (default 8000).")(command)
    return click.option("--host", help="Bind host (default 0.0.0.0).")(command)


@click.group(invoke_without_command=True)
@click.version_option(package_name="oportal")
@mcp_option
@server_options
@click.pass_context
def main(ctx: click.Context, **options) -> None:
    """Serve Portal, REST and Streamable HTTP MCP at /mcp."""
    if ctx.invoked_subcommand is None:
        ctx.invoke(run, **options)
    elif ctx.invoked_subcommand == "mcp" and not options["mcp_enabled"]:
        raise click.UsageError("--no-mcp cannot be used with the mcp command.")
    else:
        ctx.default_map = {ctx.invoked_subcommand: options}


@main.command()
@mcp_option
@server_options
def run(mcp_enabled: bool, **options) -> None:
    """Start the viewer, REST API and Streamable HTTP MCP."""
    start(transport="streamable-http" if mcp_enabled else None, **options)


@main.command()
@click.option("--transport", type=click.Choice(["stdio", "streamable-http"]), default="stdio", show_default=True)
@server_options
def mcp(transport: str, **options) -> None:
    """Connect to a running Portal server over stdio by default."""
    start(transport=transport, **options)


def start(host: str | None, port: int | None, api_key: str | None, config: Path | None,
          cwd: Path | None, isolated: bool, no_persist: bool, transport: str | None,
          admin_api_key: str | None = None) -> None:
    if transport:
        from . import mcp_server

    if transport != "stdio":
        click.echo(f"Open WebUI Portal v{version('oportal')}")

    # A remote stdio target must never receive a local key implicitly.
    url = os.getenv("PORTAL_URL")
    remote = transport == "stdio" and bool(url)
    settings = {}
    home = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    system = Path("/etc/oportal/config.toml")
    user = config or home / "oportal/config.toml"
    try:
        if not isolated and not remote and system.is_file():
            settings.update(tomllib.loads(system.read_text(encoding="utf-8")))
        if config or (not isolated and not remote and user.is_file()):
            settings.update(tomllib.loads(user.read_text(encoding="utf-8")))
        if cwd:
            os.chdir(cwd)

        if api_key is None:
            api_key = os.getenv("PORTAL_API_KEY")
            key_file = os.getenv("PORTAL_API_KEY_FILE")
            if api_key is not None and key_file is not None:
                raise click.UsageError("PORTAL_API_KEY and PORTAL_API_KEY_FILE are mutually exclusive.")
            if key_file:
                api_key = Path(key_file).read_text().strip()

        if transport == "stdio":
            if admin_api_key is not None:
                raise click.UsageError("--admin-api-key configures a server. Use --api-key for a stdio connection.")
        elif admin_api_key is None:
            admin_api_key = os.getenv("PORTAL_ADMIN_API_KEY")
            admin_file = os.getenv("PORTAL_ADMIN_API_KEY_FILE")
            if admin_api_key is not None and admin_file is not None:
                raise click.UsageError("Specify only one admin API key source in the environment.")
            if admin_file is not None:
                admin_api_key = Path(admin_file).read_text().strip()
            if admin_api_key is None:
                admin_api_key = settings.get("admin_api_key")

        api_key = api_key or settings.get("api_key")
        if api_key is not None and not isinstance(api_key, str):
            raise click.UsageError("api_key must be a string.")

        saved = Path("portal.key")
        if not api_key and admin_api_key is None and not remote:
            if not saved.exists() and transport != "stdio":
                with os.fdopen(os.open(saved, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
                    file.write(secrets.token_hex(32) + "\n")
            if saved.is_file():
                api_key = saved.read_text().strip()
                if transport != "stdio":
                    click.echo(f"API key stored in {saved.resolve()}")
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise click.ClickException(str(exc)) from exc

    if api_key is None and admin_api_key is None:
        raise click.UsageError("Set PORTAL_API_KEY or pass --api-key.")
    if api_key is not None and not api_key.strip():
        raise click.UsageError("The API key must not be blank.")
    if transport == "stdio":
        mcp_server.stdio((url or "http://127.0.0.1:8000").rstrip("/"), api_key)
        return

    host = host or settings.get("host", "0.0.0.0")
    port = port if port is not None else settings.get("port", 8000)
    if not isinstance(host, str) or not host or type(port) is not int or not 0 <= port <= 65535:
        raise click.UsageError("Expected a host string and a port between 0 and 65535.")

    if "require_approval" in settings:
        os.environ.setdefault("PORTAL_REQUIRE_APPROVAL", str(settings["require_approval"]))
    if no_persist:
        os.environ["PORTAL_PERSIST"] = "0"
    database_url = os.getenv("PORTAL_DATABASE_URL")
    database_file = os.getenv("PORTAL_DATABASE_URL_FILE")
    if database_url and database_file:
        raise click.UsageError("PORTAL_DATABASE_URL and PORTAL_DATABASE_URL_FILE are mutually exclusive.")
    if database_file:
        try:
            database_url = Path(database_file).read_text().strip()
        except (OSError, UnicodeError) as exc:
            raise click.ClickException(str(exc)) from exc
    database_url = database_url or settings.get("database_url")
    if database_url is not None and not isinstance(database_url, str):
        raise click.UsageError("database_url must be a string.")
    if database_url:
        os.environ["PORTAL_DATABASE_URL"] = database_url
    if "webhooks" in settings and "PORTAL_WEBHOOKS" not in os.environ:
        os.environ["PORTAL_WEBHOOKS"] = json.dumps(settings["webhooks"])
    if admin_api_key is not None:
        if not isinstance(admin_api_key, str) or not admin_api_key.strip() or admin_api_key == api_key:
            raise click.UsageError("The admin API key must be a non-empty string distinct from the API key.")
        os.environ["PORTAL_ADMIN_API_KEY"] = admin_api_key
    if api_key is not None:
        os.environ["PORTAL_API_KEY"] = api_key
    from .main import PortalServer, app

    server = mcp_server.http_app() if transport else app
    proxies = os.getenv("PORTAL_FORWARDED_ALLOW_IPS", "")
    uvicorn_config = uvicorn.Config(server, host=host, port=port, proxy_headers=bool(proxies), forwarded_allow_ips=proxies)
    try:
        PortalServer(uvicorn_config).run()
    except KeyboardInterrupt:
        pass
