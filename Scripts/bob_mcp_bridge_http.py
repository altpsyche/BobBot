"""
BobBot MCP Bridge (HTTP) - persistent MCP server started once on editor launch.

Unlike bob_mcp_bridge.py (stdio, spawned per claude invocation), this server
runs continuously and accepts connections from any Claude Code instance via
HTTP transport. This eliminates the 3-5s cold start per message.

Endpoint: http://127.0.0.1:{BOB_MCP_BRIDGE_PORT}/mcp
Transport: streamable-http (MCP spec)

Usage (via venv):
  <Saved/BobBot/.venv/Scripts/python.exe> bob_mcp_bridge_http.py
"""

import socket
import json
import sys
import os
import time
import importlib
import importlib.util

# Ensure both Scripts/ and Scripts/tools/ are on sys.path.
# Scripts/ is needed for `from tools import _common` (package import).
# Scripts/tools/ is needed for `from _common import _exec` (bare import inside tool modules).
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_TOOLS_DIR = os.path.join(_SCRIPT_DIR, "tools")
for _d in (_SCRIPT_DIR, _TOOLS_DIR):
    if _d not in sys.path:
        sys.path.insert(0, _d)

from mcp.server.fastmcp import FastMCP


def _int_env(key, default):
    """Parse an int env var, tolerating a missing OR set-but-empty value.

    os.environ.get(key, default) only applies the default when the key is
    absent; a key present with "" bypasses it and int("") raises ValueError.
    Env vars set via setenv/os.environ[...] with an empty value hit exactly
    that, so every int-valued env read must go through this.
    """
    raw = (os.environ.get(key) or "").strip()
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def _str_env(key, default):
    """Return a string env var, treating missing OR empty as the default."""
    return (os.environ.get(key) or "").strip() or default


BRIDGE_PORT = _int_env("BOB_MCP_BRIDGE_PORT", 13580)
BRIDGE_TOKEN = os.environ.get("BOB_BRIDGE_TOKEN", "")

# Token-gated MCP path. When a token is configured, the endpoint lives
# at /mcp/<token> instead of /mcp. Anyone who doesn't know the path gets
# Starlette's default 404. This replaces the old X-Bobbot-Token header
# approach which silently failed because the MCP client library deprecated
# custom headers (streamable_http.py: "Deprecated - no longer used").
_MCP_PATH = "/mcp/{}".format(BRIDGE_TOKEN) if BRIDGE_TOKEN else "/mcp"

mcp = FastMCP("unreal-engine", host="127.0.0.1", port=BRIDGE_PORT,
              streamable_http_path=_MCP_PATH)

UE_HOST = _str_env("BOB_MCP_HOST", "127.0.0.1")
UE_PORT = _int_env("BOB_MCP_PORT", 13579)

import threading as _threading
_socket = None
_socket_lock = _threading.Lock()
_MAX_RETRIES = 3
_RETRY_DELAY = 1.0
_SOCKET_TIMEOUT = 120 if os.environ.get("BOB_PERMISSION_MODE") == "ask_before_edits" else 60


# --------------------------------------------------------------------------- #
# Connection management (same as stdio bridge)
# --------------------------------------------------------------------------- #
def _send_auth_handshake(sock):
    """Send the auth token as the first message after connecting.
    The TCP server expects this when BOB_BRIDGE_TOKEN is set; otherwise the
    server closes the connection. No-op when no token is configured.
    """
    if not BRIDGE_TOKEN:
        return
    msg = json.dumps({"type": "auth", "token": BRIDGE_TOKEN}).encode("utf-8") + b"\n"
    sock.sendall(msg)
    # Read the auth response
    buf = b""
    while b"\n" not in buf:
        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("UE server closed connection during auth")
        buf += chunk
    line = buf.split(b"\n", 1)[0]
    resp = json.loads(line.decode("utf-8"))
    if not resp.get("success"):
        raise ConnectionError(
            "UE server rejected auth: {}".format(resp.get("error", "unknown")))


def _get_connection():
    """Get or create a TCP connection to the UE server."""
    global _socket
    if _socket is None:
        _socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        _socket.settimeout(_SOCKET_TIMEOUT)
        _socket.connect((UE_HOST, UE_PORT))
        try:
            _send_auth_handshake(_socket)
        except Exception:
            try:
                _socket.close()
            except OSError:
                pass
            _socket = None
            raise
    return _socket


def _disconnect():
    """Close the TCP connection."""
    global _socket
    if _socket:
        try:
            _socket.close()
        except OSError:
            pass
        _socket = None


_TIMEOUT_CEILING_S = 300


def _send_and_receive(msg: dict) -> dict:
    """Send a JSON message and receive the response, with auto-reconnect.
    Lock ensures concurrent tool calls don't corrupt socket state.

    Honors msg["timeout"] (seconds, clamped to [1, _TIMEOUT_CEILING_S]) by
    overriding the per-socket timeout for this call only. Pops the field
    from the payload so it doesn't reach the UE side.
    """
    override = msg.pop("timeout", None)
    effective_timeout = _SOCKET_TIMEOUT
    if isinstance(override, (int, float)) and override > 0:
        effective_timeout = max(1, min(int(override), _TIMEOUT_CEILING_S))

    with _socket_lock:
        # Retry only applies before the request body is on the wire. Once
        # sendall() succeeds the UE side may have already started executing —
        # retrying would re-send the payload and double-execute mutating tools.
        request_written = False

        for attempt in range(_MAX_RETRIES + 1):
            try:
                sock = _get_connection()
                prev_timeout = None
                try:
                    prev_timeout = sock.gettimeout()
                    sock.settimeout(effective_timeout)
                except OSError:
                    pass
                try:
                    data = json.dumps(msg).encode("utf-8") + b"\n"
                    sock.sendall(data)
                    request_written = True

                    buf = b""
                    while b"\n" not in buf:
                        chunk = sock.recv(65536)
                        if not chunk:
                            raise ConnectionError("UE server closed connection")
                        buf += chunk

                    line = buf.split(b"\n", 1)[0]
                    return json.loads(line.decode("utf-8"))
                finally:
                    if prev_timeout is not None:
                        try:
                            sock.settimeout(prev_timeout)
                        except OSError:
                            pass

            except ConnectionRefusedError:
                _disconnect()
                if not request_written and attempt < _MAX_RETRIES:
                    time.sleep(_RETRY_DELAY)
                    continue
                return {
                    "success": False,
                    "error": (
                        "Cannot connect to Unreal Engine on {}:{}. "
                        "Make sure the editor is open and the BobBot plugin is loaded. "
                        "Check the BobBot panel in UE (Window > BobBot) for server status."
                    ).format(UE_HOST, UE_PORT),
                }

            except (ConnectionError, OSError) as e:
                _disconnect()
                if request_written:
                    return {
                        "success": False,
                        "error": (
                            "UE connection lost after request was sent; reply may be lost. "
                            "Tool may have executed — verify state before retrying. ({})"
                        ).format(str(e)),
                    }
                if attempt < _MAX_RETRIES:
                    time.sleep(_RETRY_DELAY)
                    continue
                return {
                    "success": False,
                    "error": "Connection failed after {} attempts: {}".format(
                        _MAX_RETRIES + 1, str(e)),
                }

            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                _disconnect()
                return {
                    "success": False,
                    "error": "Invalid response from UE server: {}".format(str(e)),
                }


# --------------------------------------------------------------------------- #
# Tool auto-discovery
# --------------------------------------------------------------------------- #
def _load_tools_from(tools_dir, label=""):
    """Scan a directory for .py files with a register() function and load them."""
    if not os.path.isdir(tools_dir):
        return

    count = 0
    for fname in sorted(os.listdir(tools_dir)):
        if not fname.endswith(".py") or fname.startswith("_"):
            continue
        modname = fname[:-3]
        filepath = os.path.join(tools_dir, fname)
        try:
            spec = importlib.util.spec_from_file_location(
                "bobbot_tools.{}".format(modname), filepath)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if hasattr(mod, "register"):
                mod.register(mcp, _send_and_receive)
                count += 1
        except Exception as e:
            print("BobBot HTTP: Failed to load tool '{}' from {}: {}".format(
                modname, tools_dir, e), file=sys.stderr)
    if count > 0:
        print("BobBot HTTP: Loaded {} {}tool(s) from {}".format(
            count, label, tools_dir), file=sys.stderr)


def _register_all_tools():
    """Discover and register tools from built-in and project directories."""
    _load_tools_from(os.path.join(_SCRIPT_DIR, "tools"))

    project_root = os.environ.get("BOB_PROJECT_ROOT", "")
    if project_root:
        project_tools = os.path.join(os.path.abspath(project_root), "BobBot", "tools")
        _load_tools_from(project_tools, label="project ")


# Initialize shared helpers before tool discovery
import _common
_common.init(_send_and_receive)

_register_all_tools()


def _write_manifest():
    """Persist the tool registry to disk for the InfoTab + doc autogen.
    Bare import — tools/ is on sys.path; `from tools import _registry` would
    create a separate module instance with an empty registry."""
    try:
        import _registry
    except Exception as e:
        print("BobBot: registry import failed: {}".format(e), file=sys.stderr)
        return
    project_root = os.environ.get("BOB_PROJECT_ROOT", "")
    if not project_root:
        print("BobBot: BOB_PROJECT_ROOT unset; skipping manifest write",
              file=sys.stderr)
        return
    manifest_dir = os.path.join(project_root, "Saved", "BobBot")
    try:
        os.makedirs(manifest_dir, exist_ok=True)
    except OSError as e:
        print("BobBot: manifest dir mkdir failed ({}): {}".format(
            manifest_dir, e), file=sys.stderr)
        return
    manifest_path = os.path.join(manifest_dir, ".tool_manifest.json")
    if _registry.write_tool_manifest(manifest_path):
        print("BobBot: manifest written ({} tools) to {}".format(
            len(_registry._TOOL_REGISTRY), manifest_path), file=sys.stderr)
    else:
        print("BobBot: manifest write FAILED ({} -> {}; registry has {} tools)".format(
            manifest_dir, manifest_path, len(_registry._TOOL_REGISTRY)),
            file=sys.stderr)


_write_manifest()

import atexit
atexit.register(_disconnect)

if __name__ == "__main__":
    # Enable SO_REUSEADDR so bridge can rebind immediately after restart
    # (without waiting for TIME_WAIT to expire)
    import socket as _sock
    _orig_bind = _sock.socket.bind
    def _reuse_bind(self, address):
        try:
            self.setsockopt(_sock.SOL_SOCKET, _sock.SO_REUSEADDR, 1)
        except Exception:
            pass
        return _orig_bind(self, address)
    _sock.socket.bind = _reuse_bind

    auth_status = "token-gated path {}".format(_MCP_PATH) if BRIDGE_TOKEN else "open localhost /mcp"
    print("BobBot HTTP bridge starting on http://{}:{}{} ({})".format(
        "127.0.0.1", BRIDGE_PORT, _MCP_PATH, auth_status), file=sys.stderr, flush=True)
    try:
        mcp.run(transport="streamable-http")
    except SystemExit as e:
        if e.code != 0:
            print("BobBot HTTP bridge exited with code {}".format(e.code), file=sys.stderr, flush=True)
    except Exception as e:
        print("BobBot HTTP bridge FATAL: {}".format(e), file=sys.stderr, flush=True)
        import traceback
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
