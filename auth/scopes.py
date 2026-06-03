"""
Looker Studio OAuth Scopes

Centralizes OAuth scope definitions for the Looker Studio MCP server.
"""
import logging

logger = logging.getLogger(__name__)

_ENABLED_TOOLS = None

USERINFO_EMAIL_SCOPE = "https://www.googleapis.com/auth/userinfo.email"
USERINFO_PROFILE_SCOPE = "https://www.googleapis.com/auth/userinfo.profile"
OPENID_SCOPE = "openid"

DATASTUDIO_SCOPE = "https://www.googleapis.com/auth/datastudio"
DATASTUDIO_READONLY_SCOPE = "https://www.googleapis.com/auth/datastudio.readonly"

BASE_SCOPES = [
    USERINFO_EMAIL_SCOPE,
    USERINFO_PROFILE_SCOPE,
    OPENID_SCOPE,
]

DATASTUDIO_SCOPES = [
    DATASTUDIO_SCOPE,
    DATASTUDIO_READONLY_SCOPE,
]

TOOL_SCOPES_MAP = {
    "datastudio": DATASTUDIO_SCOPES,
}


def set_enabled_tools(enabled_tools):
    """Set the globally enabled tools list."""
    global _ENABLED_TOOLS
    _ENABLED_TOOLS = enabled_tools
    logger.info(f"Enabled tools set for scope management: {enabled_tools}")


def get_current_scopes():
    """Return scopes for currently enabled tools plus base scopes."""
    enabled_tools = _ENABLED_TOOLS
    if enabled_tools is None:
        enabled_tools = TOOL_SCOPES_MAP.keys()

    scopes = BASE_SCOPES.copy()
    for tool in enabled_tools:
        if tool in TOOL_SCOPES_MAP:
            scopes.extend(TOOL_SCOPES_MAP[tool])

    return list(set(scopes))


def get_scopes_for_tools(enabled_tools=None):
    """Return scopes for the given enabled tools."""
    if enabled_tools is None:
        enabled_tools = TOOL_SCOPES_MAP.keys()

    scopes = BASE_SCOPES.copy()
    for tool in enabled_tools:
        if tool in TOOL_SCOPES_MAP:
            scopes.extend(TOOL_SCOPES_MAP[tool])

    return list(set(scopes))


SCOPES = get_scopes_for_tools()
