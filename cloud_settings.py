"""In-memory cloud credentials. Only public settings and model IDs leave this module."""
from dataclasses import dataclass, field
import http.client
import json
import os
import re
import secrets
import threading
from urllib.parse import urlsplit, urlunsplit


@dataclass(frozen=True, repr=False)
class Credentials:
    base: str
    key: str = field(repr=False)
    model: str = ""


def normalize(value):
    """Canonical roots keep a saved key bound to the original endpoint."""
    if not isinstance(value, str):
        raise ValueError("请填写 API 地址。")
    value = value.strip()
    if (not value or len(value) > 2048 or not value.isascii() or not value.isprintable()
            or any(c in value for c in (" ", "\\", "#", "?", "@"))):
        raise ValueError("请填写不含账号、密钥或查询参数的 API 根地址。")
    try:
        parts = urlsplit(value)
        name, port = parts.hostname, parts.port
    except ValueError:
        raise ValueError("接口地址或端口格式不正确。") from None
    if (not name or parts.port == 0 or parts.username is not None or parts.password is not None
            or not re.fullmatch(r"[a-zA-Z0-9.:\-]+", name) or parts.netloc.endswith(":")):
        raise ValueError("请填写有效的完整 API 地址。")
    if parts.scheme != "https" and not (parts.scheme == "http" and name in ("localhost","127.0.0.1","::1")):
        raise ValueError("云端 API 请使用 HTTPS。只有本机回环地址可用 HTTP。")
    path = parts.path.rstrip("/")
    for suffix in ("/chat/completions","/models"):
        if path.endswith(suffix):
            path = path[:-len(suffix)].rstrip("/")
            break
    if any(part in (".","..") for part in path.split("/")):
        raise ValueError("请使用完整路径，移除相对路径段。")
    authority = ("["+name+"]") if ":" in name else name
    if port is not None:
        authority += ":"+str(port)
    if parts.netloc.lower() != authority:
        raise ValueError("接口主机名或端口格式不正确。")
    return urlunsplit((parts.scheme,authority,path,"",""))


def connect(config, timeout=40):
    if not config.base or not config.key:
        raise PermissionError()
    url = urlsplit(config.base)
    if url.scheme not in ("http","https") or not url.hostname:
        raise ValueError("请检查云端 API 地址。")
    cls = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    return (cls(url.hostname, url.port, timeout=timeout),
            {"Content-Type":"application/json","Authorization":"Bearer "+config.key},
            url.path.rstrip("/"))


def contains_key(text, key):
    return bool(key and (text == key or (len(key) >= 6 and key in text)))


def model_ids(payload, key=""):
    if isinstance(payload, dict):
        payload = payload.get("data", payload.get("models", []))
    if not isinstance(payload, list):
        return []
    ids = {}
    for row in payload:
        name = (row.get("id") or row.get("name")) if isinstance(row, dict) else row
        if (isinstance(name,str) and 0 < len(name.strip()) <= 180 and name.isprintable()
                and name.strip() not in (":auto",":manual") and not contains_key(name.strip(),key)):
            ids[name.strip()] = None
    return list(ids)


def probe(config):
    """GET the model catalog only. Never forward response bodies, redirects or credentials."""
    conn = None
    try:
        conn, headers, path = connect(config, 12)
        conn.request("GET", path + "/models", headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            status = response.status
            if status in (401,403):
                return {"error":f"HTTP {status} · 请核对 API Key 和模型访问权限。"}
            if status == 429:
                return {"error":"HTTP 429 · 请求过于频繁或额度受限，请稍后重试。"}
            if 300 <= status < 400:
                return {"error":"接口要求重定向。请填写服务商的最终 API 根地址。"}
            return {"error":f"模型列表返回 HTTP {status}。请检查地址，或手动填写模型 ID。"}
        models = model_ids(json.loads(response.read(4_000_000)),config.key)
        if not models:
            return {"error":"接口没有返回可选的模型 ID，可手动填写。"}
        return {"models":models}
    except (TimeoutError, OSError, http.client.HTTPException, ValueError, TypeError, RecursionError):
        return {"error":"无法读取模型列表。请检查地址、网络和证书，或手动填写模型 ID。"}
    finally:
        if conn is not None:
            conn.close()


class CloudSettings:
    def __init__(self):
        self._guard = threading.Lock()
        self._session = None
        self._revision = secrets.token_hex(12)

    def _current(self):
        if self._session:
            return self._session
        return Credentials(os.environ.get("BIODESK_BASE_URL",""), os.environ.get("BIODESK_API_KEY",""))

    def current(self):
        with self._guard:
            return self._current()

    def _public(self):
        config = self._current()
        try:
            base = normalize(config.base)
            if contains_key(base,config.key):
                base = ""
        except ValueError:
            base = ""
        return dict(base=base,model=config.model,configured=bool(config.base and config.key),
                    session=self._session is not None,revision=self._revision)

    def request(self, data):
        if not isinstance(data,dict):
            raise ValueError("设置格式无效。")
        op = data.get("op")
        with self._guard:
            if op == "status":
                return self._public()
            if op not in ("test","save","clear"):
                raise ValueError("不支持此设置操作。")
            if data.get("revision") != self._revision:
                raise ValueError("设置已在其他窗口更改，请关闭后重新打开设置。")
            if op == "clear":
                self._session = None
                self._revision = secrets.token_hex(12)
                return self._public()
            original = self._current()
            base = normalize(data.get("base"))
            key = data.get("key","")
            model = data.get("model","")
            if not isinstance(key,str) or not isinstance(model,str):
                raise ValueError("请检查密钥和模型 ID。")
            key,model = key.strip(),model.strip()
            if not key:
                # Only reuse credentials for the exact same base. In particular
                # changing the domain, port or path must never forward an old key.
                if not original.key or base != original.base.rstrip("/"):
                    raise ValueError("请填写 API Key。更换地址后需要重新填写密钥。")
                key = original.key
            if not re.fullmatch(r"[\x21-\x7e]{1,4096}",key):
                raise ValueError("请只粘贴 API Key，去掉 Bearer、空格和换行。")
            if contains_key(base,key) or contains_key(model,key):
                raise ValueError("API Key 只能填在密钥框中。")
            if len(model) > 180 or (model and not model.isprintable()) or model in (":auto",":manual"):
                raise ValueError("请输入有效的模型 ID。")
            draft = Credentials(base,key,model)
            if op == "save":
                if not model:
                    raise ValueError("请从列表选择模型，或手动填写模型 ID。")
                self._session = draft
                self._revision = secrets.token_hex(12)
                return self._public()
        # Never hold the session lock over a network request.
        return dict(base=base,**probe(draft))


settings = CloudSettings()
