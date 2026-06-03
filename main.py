import argparse
import logging
import os
import socket
import sys
from importlib import metadata
from dotenv import load_dotenv

from auth.oauth_config import reload_oauth_config
from core.log_formatter import EnhancedLogFormatter
from core.utils import check_credentials_directory_permissions
from core.server import server, set_transport_mode, configure_server_for_http
from core.tool_tier_loader import resolve_tools_from_tier
from core.tool_registry import set_enabled_tools as set_enabled_tool_names, wrap_server_tool_method, filter_server_tools

dotenv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
load_dotenv(dotenv_path=dotenv_path)

logging.getLogger('googleapiclient.discovery_cache').setLevel(logging.ERROR)

reload_oauth_config()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

try:
    root_logger = logging.getLogger()
    log_file_dir = os.path.dirname(os.path.abspath(__file__))
    log_file_path = os.path.join(log_file_dir, 'mcp_server_debug.log')

    file_handler = logging.FileHandler(log_file_path, mode='a')
    file_handler.setLevel(logging.DEBUG)

    file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(process)d - %(threadName)s '
        '[%(module)s.%(funcName)s:%(lineno)d] - %(message)s'
    )
    file_handler.setFormatter(file_formatter)
    root_logger.addHandler(file_handler)

    logger.debug(f"Detailed file logging configured to: {log_file_path}")
except Exception as e:
    sys.stderr.write(f"CRITICAL: Failed to set up file logging to '{log_file_path}': {e}\n")

def safe_print(text):
    if not sys.stderr.isatty():
        logger.debug(f"[MCP Server] {text}")
        return

    try:
        print(text, file=sys.stderr)
    except UnicodeEncodeError:
        print(text.encode('ascii', errors='replace').decode(), file=sys.stderr)

def configure_safe_logging():
    class SafeEnhancedFormatter(EnhancedLogFormatter):
        def format(self, record):
            try:
                return super().format(record)
            except UnicodeEncodeError:
                service_prefix = self._get_ascii_prefix(record.name, record.levelname)
                safe_msg = str(record.getMessage()).encode('ascii', errors='replace').decode('ascii')
                return f"{service_prefix} {safe_msg}"

    for handler in logging.root.handlers:
        if isinstance(handler, logging.StreamHandler) and handler.stream.name in ['<stderr>', '<stdout>']:
            safe_formatter = SafeEnhancedFormatter(use_colors=True)
            handler.setFormatter(safe_formatter)

def main():
    """
    Main entry point for the Looker Studio MCP server.
    Uses FastMCP's native streamable-http transport.
    """
    configure_safe_logging()

    parser = argparse.ArgumentParser(description='Looker Studio MCP Server')
    parser.add_argument('--single-user', action='store_true',
                        help='Run in single-user mode - bypass session mapping and use any credentials from the credentials directory')
    parser.add_argument('--tools', nargs='*',
                        choices=['datastudio', 'linking'],
                        help='Specify which tool modules to register. If not provided, all modules are registered.')
    parser.add_argument('--tool-tier', choices=['core', 'extended', 'complete'],
                        help='Load tools based on tier level. Can be combined with --tools to filter modules.')
    parser.add_argument('--transport', choices=['stdio', 'streamable-http'], default='stdio',
                        help='Transport mode: stdio (default) or streamable-http')
    args = parser.parse_args()

    port = int(os.getenv("PORT", os.getenv("WORKSPACE_MCP_PORT", 8000)))
    base_uri = os.getenv("WORKSPACE_MCP_BASE_URI", "http://localhost")
    external_url = os.getenv("WORKSPACE_EXTERNAL_URL")
    display_url = external_url if external_url else f"{base_uri}:{port}"

    safe_print("Looker Studio MCP Server")
    safe_print("=" * 28)
    safe_print("Server Information:")
    try:
        version = metadata.version("looker-studio-mcp")
    except metadata.PackageNotFoundError:
        version = "dev"
    safe_print(f"   Version: {version}")
    safe_print(f"   Transport: {args.transport}")
    if args.transport == 'streamable-http':
        safe_print(f"   URL: {display_url}")
        safe_print(f"   OAuth Callback: {display_url}/oauth2callback")
    safe_print(f"   Mode: {'Single-user' if args.single_user else 'Multi-user'}")
    safe_print(f"   Python: {sys.version.split()[0]}")
    safe_print("")

    safe_print("Active Configuration:")

    client_secret = os.getenv('GOOGLE_OAUTH_CLIENT_SECRET', 'Not Set')
    redacted_secret = f"{client_secret[:4]}...{client_secret[-4:]}" if len(client_secret) > 8 else "Invalid or too short"

    config_vars = {
        "GOOGLE_OAUTH_CLIENT_ID": os.getenv('GOOGLE_OAUTH_CLIENT_ID', 'Not Set'),
        "GOOGLE_OAUTH_CLIENT_SECRET": redacted_secret,
        "GOOGLE_MCP_CREDENTIALS_DIR": os.getenv('GOOGLE_MCP_CREDENTIALS_DIR', 'Not Set (using default)'),
        "USER_GOOGLE_EMAIL": os.getenv('USER_GOOGLE_EMAIL', 'Not Set'),
        "MCP_SINGLE_USER_MODE": os.getenv('MCP_SINGLE_USER_MODE', 'false'),
        "MCP_ENABLE_OAUTH21": os.getenv('MCP_ENABLE_OAUTH21', 'false'),
        "OAUTHLIB_INSECURE_TRANSPORT": os.getenv('OAUTHLIB_INSECURE_TRANSPORT', 'false'),
        "GOOGLE_CLIENT_SECRET_PATH": os.getenv('GOOGLE_CLIENT_SECRET_PATH', 'Not Set'),
        "WORKSPACE_EXTERNAL_URL": os.getenv('WORKSPACE_EXTERNAL_URL', 'Not Set'),
    }

    for key, value in config_vars.items():
        safe_print(f"   - {key}: {value}")
    safe_print("")

    tool_imports = {
        'datastudio': lambda: __import__('gdatastudio.datastudio_tools'),
        'linking': lambda: __import__('gdatastudio.linking_tools'),
    }

    tool_icons = {
        'datastudio': 'REST',
        'linking': 'URL',
    }

    if args.tool_tier is not None:
        try:
            tier_tools, suggested_services = resolve_tools_from_tier(args.tool_tier, args.tools)

            if args.tools is not None:
                tools_to_import = args.tools
            else:
                tools_to_import = suggested_services

            set_enabled_tool_names(set(tier_tools))
        except Exception as e:
            safe_print(f"Error loading tools for tier '{args.tool_tier}': {e}")
            sys.exit(1)
    elif args.tools is not None:
        tools_to_import = args.tools
        set_enabled_tool_names(None)
    else:
        tools_to_import = tool_imports.keys()
        set_enabled_tool_names(None)

    wrap_server_tool_method(server)

    from auth.scopes import set_enabled_tools
    set_enabled_tools(['datastudio'])

    safe_print(f"Loading {len(tools_to_import)} tool module{'s' if len(tools_to_import) != 1 else ''}:")
    for tool in tools_to_import:
        tool_imports[tool]()
        label = "Data Studio REST API" if tool == "datastudio" else "Linking API URL builders"
        safe_print(f"   [{tool_icons[tool]}] {tool} - {label}")
    safe_print("")

    filter_server_tools(server)

    safe_print("Configuration Summary:")
    safe_print(f"   Modules Loaded: {len(tools_to_import)}/{len(tool_imports)}")
    if args.tool_tier is not None:
        if args.tools is not None:
            safe_print(f"   Tool Tier: {args.tool_tier} (filtered to {', '.join(args.tools)})")
        else:
            safe_print(f"   Tool Tier: {args.tool_tier}")
    safe_print(f"   Log Level: {logging.getLogger().getEffectiveLevel()}")
    safe_print("")

    if args.single_user:
        os.environ['MCP_SINGLE_USER_MODE'] = '1'
        safe_print("Single-user mode enabled")
        safe_print("")

    try:
        safe_print("Checking credentials directory permissions...")
        check_credentials_directory_permissions()
        safe_print("Credentials directory permissions verified")
        safe_print("")
    except (PermissionError, OSError) as e:
        safe_print(f"Credentials directory permission check failed: {e}")
        safe_print("   Please ensure the service has write permissions to create/access the credentials directory")
        logger.error(f"Failed credentials directory permission check: {e}")
        sys.exit(1)

    try:
        set_transport_mode(args.transport)

        if args.transport == 'streamable-http':
            configure_server_for_http()
            safe_print("")
            safe_print(f"Starting HTTP server on {base_uri}:{port}")
            if external_url:
                safe_print(f"   External URL: {external_url}")
        else:
            safe_print("")
            safe_print("Starting STDIO server")
            from auth.oauth_callback_server import ensure_oauth_callback_available
            success, error_msg = ensure_oauth_callback_available('stdio', port, base_uri)
            if success:
                safe_print(f"   OAuth callback server started on {display_url}/oauth2callback")
            else:
                warning_msg = "   Warning: Failed to start OAuth callback server"
                if error_msg:
                    warning_msg += f": {error_msg}"
                safe_print(warning_msg)

        safe_print("Ready for MCP connections")
        safe_print("")

        if args.transport == 'streamable-http':
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(('', port))
            except OSError as e:
                safe_print(f"Socket error: {e}")
                safe_print(f"Port {port} is already in use. Cannot start HTTP server.")
                sys.exit(1)

            server.run(transport="streamable-http", host="0.0.0.0", port=port)
        else:
            server.run()
    except KeyboardInterrupt:
        safe_print("\nServer shutdown requested")
        from auth.oauth_callback_server import cleanup_oauth_callback_server
        cleanup_oauth_callback_server()
        sys.exit(0)
    except Exception as e:
        safe_print(f"\nServer error: {e}")
        logger.error(f"Unexpected error running server: {e}", exc_info=True)
        from auth.oauth_callback_server import cleanup_oauth_callback_server
        cleanup_oauth_callback_server()
        sys.exit(1)

if __name__ == "__main__":
    main()
