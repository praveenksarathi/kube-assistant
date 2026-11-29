"""
Application Analyser node.

Inspects a workspace directory and extracts deployment-relevant information:
- Application type (python_fastapi, nodejs_express, java_spring_boot, etc.)
- Listening port
- Health check endpoint
- Environment variable names (never values)
- Entry point
- Dockerfile presence

Uses rule-based detection first, LLM as fallback for ambiguous cases.
Sets clarifications_needed if blocking information is missing.
"""

import re
from pathlib import Path
from typing import Optional

from app.agents.state import AppContext, WorkflowState
from app.core.logging import get_logger

logger = get_logger(__name__)

# Files to read for analysis (in priority order)
_ANALYSIS_FILES = [
    "Dockerfile",
    "requirements.txt",
    "pyproject.toml",
    "package.json",
    "pom.xml",
    "build.gradle",
    "go.mod",
    "app.py",
    "main.py",
    "index.js",
    "server.js",
    "app.js",
    "manage.py",
]

# App type detection rules: (file_pattern, content_pattern, app_type)
_DETECTION_RULES = [
    ("requirements.txt", r"fastapi", "python_fastapi"),
    ("requirements.txt", r"flask", "python_flask"),
    ("requirements.txt", r"django", "python_django"),
    ("pyproject.toml", r"fastapi", "python_fastapi"),
    ("pyproject.toml", r"flask", "python_flask"),
    ("package.json", r'"express"', "nodejs_express"),
    ("package.json", r'"next"', "nodejs_nextjs"),
    ("package.json", r'"react"', "nodejs_react"),
    ("pom.xml", r"spring-boot", "java_spring_boot"),
    ("build.gradle", r"spring-boot", "java_spring_boot"),
    ("go.mod", r"module ", "golang"),
    ("*.csproj", r"", "dotnet"),
]

# Port detection patterns
_PORT_PATTERNS = [
    re.compile(r"EXPOSE\s+(\d+)"),                          # Dockerfile
    re.compile(r"uvicorn.*--port\s+(\d+)"),                 # uvicorn CLI
    re.compile(r"uvicorn\.run\([^,]+,\s*port=(\d+)"),       # uvicorn.run()
    re.compile(r"app\.run\([^)]*port=(\d+)"),               # Flask
    re.compile(r"listen\((\d+)"),                            # Node.js
    re.compile(r"server\.listen\((\d+)"),                   # Node.js
    re.compile(r"PORT\s*=\s*(\d+)"),                        # env var assignment
    re.compile(r"server\.port\s*=\s*(\d+)"),                # Spring
    re.compile(r"server\.port:\s*(\d+)"),                   # application.yml
]

# Health endpoint patterns
_HEALTH_PATTERNS = [
    re.compile(r'["\'](/health(?:z|check)?)["\']'),
    re.compile(r'["\'](/actuator/health)["\']'),
    re.compile(r'["\'](/api/health)["\']'),
    re.compile(r'["\'](/ping)["\']'),
    re.compile(r'["\'](/ready)["\']'),
    re.compile(r'["\'](/readyz)["\']'),
    re.compile(r'["\'](/livez)["\']'),
]

# Common default ports by app type
_DEFAULT_PORTS = {
    "python_fastapi": 8000,
    "python_flask": 5000,
    "python_django": 8000,
    "nodejs_express": 3000,
    "nodejs_nextjs": 3000,
    "nodejs_react": 3000,
    "java_spring_boot": 8080,
    "golang": 8080,
    "dotnet": 5000,
}


def _read_file_safe(path: Path) -> str:
    """Read a file, returning empty string on any error."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:8000]
    except Exception:
        return ""


def _detect_app_type(workspace: Path) -> Optional[str]:
    """Detect application type using rule-based file matching."""
    for filename, content_pattern, app_type in _DETECTION_RULES:
        # Handle glob patterns
        if "*" in filename:
            matches = list(workspace.glob(filename))
            if matches and content_pattern == "":
                return app_type
        else:
            filepath = workspace / filename
            if filepath.exists():
                if not content_pattern:
                    return app_type
                content = _read_file_safe(filepath)
                if re.search(content_pattern, content, re.IGNORECASE):
                    return app_type
    return None


def _detect_port(workspace: Path, all_content: str) -> Optional[int]:
    """Extract the listening port from workspace files."""
    for pattern in _PORT_PATTERNS:
        match = pattern.search(all_content)
        if match:
            try:
                port = int(match.group(1))
                if 1 <= port <= 65535:
                    return port
            except ValueError:
                continue
    return None


def _detect_health_path(all_content: str) -> Optional[str]:
    """Detect health check endpoint from source files."""
    for pattern in _HEALTH_PATTERNS:
        match = pattern.search(all_content)
        if match:
            return match.group(1)
    return None


def _detect_env_var_names(all_content: str) -> list[str]:
    """
    Extract environment variable NAMES from source files.
    Never extracts values — only names.
    """
    names = set()

    # os.environ.get("VAR_NAME")
    for match in re.finditer(r'os\.environ\.get\(["\']([A-Z_][A-Z0-9_]+)["\']', all_content):
        names.add(match.group(1))

    # os.environ["VAR_NAME"]
    for match in re.finditer(r'os\.environ\[["\']([A-Z_][A-Z0-9_]+)["\']\]', all_content):
        names.add(match.group(1))

    # process.env.VAR_NAME (Node.js)
    for match in re.finditer(r'process\.env\.([A-Z_][A-Z0-9_]+)', all_content):
        names.add(match.group(1))

    # ENV VAR_NAME in Dockerfile
    for match in re.finditer(r'^ENV\s+([A-Z_][A-Z0-9_]+)', all_content, re.MULTILINE):
        names.add(match.group(1))

    # Filter out common non-secret env vars
    skip = {"PATH", "HOME", "USER", "SHELL", "TERM", "LANG", "PWD"}
    return sorted(names - skip)


async def app_analyser_node(state: WorkflowState) -> dict:
    """
    Analyse the application workspace and populate AppContext.
    Sets clarifications_needed if blocking info is missing.
    """
    # Get workspace path from application_context or intent entities
    app_ctx = state.get("application_context") or {}
    entities = state.get("intent_entities", {})

    workspace_path = app_ctx.get("workspace_path") or entities.get("workspace_path")

    # If no workspace, return minimal context with unknowns
    if not workspace_path:
        return {
            "application_context": AppContext(
                workspace_id=None,
                workspace_path=None,
                app_type=None,
                detected_port=None,
                detected_health_path=None,
                dockerfile_present=False,
                env_var_names=[],
                assumptions=[],
                unknowns=["workspace_path: no application directory provided"],
            ),
            "clarifications_needed": [
                "Please provide the path to your application directory. "
                "For example: 'my app is at /home/praveen/myapp'"
            ],
            "node_history": ["app_analyser"],
        }

    workspace = Path(workspace_path)
    if not workspace.exists():
        return {
            "application_context": AppContext(
                workspace_id=app_ctx.get("workspace_id"),
                workspace_path=workspace_path,
                app_type=None,
                detected_port=None,
                detected_health_path=None,
                dockerfile_present=False,
                env_var_names=[],
                assumptions=[],
                unknowns=[f"workspace_path: directory '{workspace_path}' does not exist"],
            ),
            "clarifications_needed": [
                f"The directory '{workspace_path}' was not found. "
                "Please check the path and try again."
            ],
            "node_history": ["app_analyser"],
        }

    # Read all analysis files
    all_content = ""
    for filename in _ANALYSIS_FILES:
        filepath = workspace / filename
        if filepath.exists():
            all_content += f"\n# {filename}\n" + _read_file_safe(filepath)

    assumptions = []
    unknowns = []
    clarifications = list(state.get("clarifications_needed", []))

    # Detect app type
    app_type = _detect_app_type(workspace)
    if app_type:
        assumptions.append(f"app_type: detected as {app_type}")
    else:
        unknowns.append("app_type: could not detect from project files")

    # Detect port
    detected_port = _detect_port(workspace, all_content)
    if not detected_port and app_type:
        detected_port = _DEFAULT_PORTS.get(app_type)
        if detected_port:
            assumptions.append(f"port: using default {detected_port} for {app_type}")
        else:
            unknowns.append("port: could not detect listening port")
            clarifications.append(
                "What port does your application listen on? "
                "(e.g. 'the app runs on port 8080')"
            )

    # Detect health path
    health_path = _detect_health_path(all_content)
    if health_path:
        assumptions.append(f"health_path: detected {health_path}")

    # Detect Dockerfile
    dockerfile_present = (workspace / "Dockerfile").exists()
    if dockerfile_present:
        assumptions.append("dockerfile_present: Dockerfile found")

    # Detect env var names
    env_var_names = _detect_env_var_names(all_content)

    logger.info(
        "app_analyser_complete",
        workspace=workspace_path,
        app_type=app_type,
        port=detected_port,
        health_path=health_path,
        unknowns=unknowns,
    )

    new_ctx = AppContext(
        workspace_id=app_ctx.get("workspace_id"),
        workspace_path=workspace_path,
        app_type=app_type,
        detected_port=detected_port,
        detected_health_path=health_path,
        dockerfile_present=dockerfile_present,
        env_var_names=env_var_names,
        assumptions=assumptions,
        unknowns=unknowns,
    )

    return {
        "application_context": new_ctx,
        "clarifications_needed": clarifications,
        "node_history": ["app_analyser"],
    }
