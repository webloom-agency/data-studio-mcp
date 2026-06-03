"""
FastMCP CLI entrypoint for Looker Studio MCP Server.
This file imports all tool modules to register them with the server instance.
Includes full initialization bootstrap that main.py provides.
"""
import logging
import os
import sys
from dotenv import load_dotenv

from auth.oauth_config import reload_oauth_config
from core.log_formatter import EnhancedLogFormatter
from core.utils import check_credentials_directory_permissions
from core.server import server, set_transport_mode, configure_server_for_http
from core.tool_registry import set_enabled_tools as set_enabled_tool_names, wrap_server_tool_method, filter_server_tools
from auth.scopes import set_enabled_tools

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

configure_safe_logging()

try:
    logger.info("Checking credentials directory permissions...")
    check_credentials_directory_permissions()
    logger.info("Credentials directory permissions verified")
except (PermissionError, OSError) as e:
    logger.error(f"Credentials directory permission check failed: {e}")
    logger.error("   Please ensure the service has write permissions to create/access the credentials directory")
    sys.exit(1)

set_transport_mode('streamable-http')
configure_server_for_http()

import gdatastudio.datastudio_tools
import gdatastudio.linking_tools

wrap_server_tool_method(server)

all_services = ['datastudio']
set_enabled_tools(all_services)
set_enabled_tool_names(None)

filter_server_tools(server)

mcp = server
app = server
