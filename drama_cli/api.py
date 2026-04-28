from __future__ import annotations

import importlib.util
import json
import os
from typing import Any, Dict, Optional, Tuple


SERVICE = "cdp_saas"
VERSION = "2022-08-01"
ACTION = "NovelAdaptProxy"
DEFAULT_REGION = "cn-north-1"


class DramaApiError(RuntimeError):
    """Raised when the NovelAdaptProxy client cannot be created or called."""


def sdk_available() -> bool:
    return importlib.util.find_spec("volcenginesdkcore") is not None


def read_env() -> Dict[str, Optional[str]]:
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
