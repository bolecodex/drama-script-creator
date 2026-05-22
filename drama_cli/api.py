from __future__ import annotations

import importlib.util
import json
import os
import shlex
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


SERVICE = "cdp_saas"
VERSION = "2022-08-01"
ACTION = "NovelAdaptProxy"
DEFAULT_REGION = "cn-north-1"
DOTENV_KEYS = {"VOLC_ACCESSKEY", "VOLC_SECRETKEY", "VOLC_REGION"}


class DramaApiError(RuntimeError):
    """Raised when the NovelAdaptProxy client cannot be created or called."""


def sdk_available() -> bool:
    return importlib.util.find_spec("volcenginesdkcore") is not None


def dotenv_paths() -> Tuple[Path, ...]:
    paths = []
    seen = set()
    explicit = os.getenv("DRAMA_ENV_FILE")
    candidates = [Path(explicit).expanduser()] if explicit else []
    candidates.extend(parent / ".env" for parent in (Path.cwd(), *Path.cwd().parents))
    for path in candidates:
        resolved = path.resolve()
        if resolved in seen or not resolved.is_file():
            continue
        seen.add(resolved)
        paths.append(resolved)
    return tuple(paths)


def parse_dotenv_line(line: str) -> Optional[Tuple[str, str]]:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    if stripped.startswith("export "):
        stripped = stripped[len("export ") :].strip()
    if "=" not in stripped:
        return None
    key, value = stripped.split("=", 1)
    key = key.strip()
    if key not in DOTENV_KEYS:
        return None
    value = value.strip()
    try:
        pieces = shlex.split(value, comments=not value.startswith(("'", '"')), posix=True)
    except ValueError:
        pieces = [value.strip("'\"")]
    parsed = pieces[0] if pieces else ""
    return key, parsed


def load_dotenv() -> None:
    for path in dotenv_paths():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            parsed = parse_dotenv_line(line)
            if not parsed:
                continue
            key, value = parsed
            if os.getenv(key) is None:
                os.environ[key] = value


def read_env() -> Dict[str, Optional[str]]:
    load_dotenv()
    return {
        "VOLC_ACCESSKEY": os.getenv("VOLC_ACCESSKEY"),
        "VOLC_SECRETKEY": os.getenv("VOLC_SECRETKEY"),
        "VOLC_REGION": os.getenv("VOLC_REGION", DEFAULT_REGION),
    }


def missing_required_env() -> Tuple[str, ...]:
    env = read_env()
    missing = [name for name in ("VOLC_ACCESSKEY", "VOLC_SECRETKEY") if not env.get(name)]
    return tuple(missing)


class NovelAdaptProxyClient:
    def __init__(self, api: Any, info: Any) -> None:
        self._api = api
        self._info = info

    @classmethod
    def from_env(cls) -> "NovelAdaptProxyClient":
        missing = missing_required_env()
        if missing:
            raise DramaApiError("缺少环境变量：" + "、".join(missing))

        try:
            from volcenginesdkcore.configuration import Configuration
            from volcenginesdkcore.universal import UniversalApi, UniversalInfo
        except ImportError as exc:
            raise DramaApiError(
                "未安装 volcengine-python-sdk，请先运行：pip install volcengine-python-sdk"
            ) from exc

        env = read_env()
        cfg = Configuration()
        cfg.ak = env["VOLC_ACCESSKEY"]
        cfg.sk = env["VOLC_SECRETKEY"]
        cfg.region = env["VOLC_REGION"] or DEFAULT_REGION

        api = UniversalApi()
        api.api_client.configuration = cfg

        info = UniversalInfo(
            method="POST",
            service=SERVICE,
            version=VERSION,
            action=ACTION,
            content_type="application/json",
        )
        return cls(api, info)

    def call(self, path_type: str, payload: Dict[str, Any]) -> Any:
        request = {"path_type": path_type, **payload}
        try:
            response = self._api.do_call(self._info, request)
        except Exception as exc:  # pragma: no cover - SDK/network specific
            raise DramaApiError(f"调用 NovelAdaptProxy 失败：{exc}") from exc
        return normalize_response(response)


def normalize_response(response: Any) -> Any:
    if isinstance(response, bytes):
        response = response.decode("utf-8", errors="replace")

    if isinstance(response, str):
        stripped = response.strip()
        if not stripped:
            return ""
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            return response

    return response
