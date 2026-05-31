import json
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import quote

from admin.config import XRAY_BIN, XRAY_CONFIG, load_server_config, reality_fingerprint, reality_port, save_server_config


def read_xray_config() -> dict[str, Any]:
    return json.loads(XRAY_CONFIG.read_text())


def write_xray_config(config: dict[str, Any]) -> None:
    XRAY_CONFIG.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n")


def get_inbound(config: dict[str, Any] | None = None) -> dict[str, Any]:
    config = config or read_xray_config()
    for inbound in config.get("inbounds", []):
        if inbound.get("protocol") == "vless":
            return inbound
    raise ValueError("VLESS inbound not found in Xray config")


def derive_public_key(private_key: str) -> str:
    result = subprocess.run(
        [str(XRAY_BIN), "x25519", "-i", private_key],
        capture_output=True,
        text=True,
        check=True,
    )
    for line in result.stdout.splitlines():
        if "Password" in line or "Public" in line:
            return line.split(":")[-1].strip()
    raise RuntimeError("Unable to derive public key")


def extract_server_settings() -> dict[str, Any]:
    cached = load_server_config()
    config = read_xray_config()
    inbound = get_inbound(config)
    reality = inbound["streamSettings"]["realitySettings"]
    short_ids = reality.get("shortIds", [""])
    short_id = next((sid for sid in short_ids if sid), short_ids[0] if short_ids else "")

    if cached.get("public_key"):
        cached["port"] = reality_port() or inbound.get("port", 443)
        cached["sni"] = reality["serverNames"][0]
        cached["dest"] = reality.get("dest", f"{reality['serverNames'][0]}:443")
        cached["short_id"] = short_id
        cached["fingerprint"] = reality_fingerprint()
        save_server_config(cached)
        return cached

    private_key = reality["privateKey"]
    server_ip = cached.get("server_ip") or _detect_server_ip()
    data = {
        "server_ip": server_ip,
        "port": reality_port() or inbound.get("port", 443),
        "sni": reality["serverNames"][0],
        "dest": reality.get("dest", f"{reality['serverNames'][0]}:443"),
        "private_key": private_key,
        "public_key": derive_public_key(private_key),
        "short_id": short_id,
        "flow": "xtls-rprx-vision",
        "fingerprint": reality_fingerprint(),
        "profile_name": cached.get("profile_name", "VPN-Reality"),
    }
    save_server_config(data)
    return data


def _detect_server_ip() -> str:
    import urllib.request

    for url in ("https://ifconfig.me", "https://api.ipify.org"):
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                return resp.read().decode().strip()
        except Exception:
            continue
    return "127.0.0.1"


def sync_active_clients(active_users: list[dict]) -> None:
    config = read_xray_config()
    inbound = get_inbound(config)
    inbound["settings"]["clients"] = [
        {"id": user["uuid"], "flow": "xtls-rprx-vision", "email": user["name"]}
        for user in active_users
        if user.get("enabled")
    ]
    write_xray_config(config)


def restart_xray() -> tuple[bool, str]:
    result = subprocess.run(
        ["systemctl", "restart", "xray"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return False, result.stderr.strip() or "Failed to restart xray"
    check = subprocess.run(["systemctl", "is-active", "xray"], capture_output=True, text=True)
    ok = check.stdout.strip() == "active"
    return ok, "active" if ok else check.stderr.strip() or "inactive"


def generate_uuid() -> str:
    result = subprocess.run([str(XRAY_BIN), "uuid"], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def build_vless_link(user: dict, server: dict[str, Any] | None = None) -> str:
    server = server or extract_server_settings()
    label = quote(user["name"], safe="")
    return (
        f"vless://{user['uuid']}@{server['server_ip']}:{server['port']}"
        f"?encryption=none&flow={server['flow']}&security=reality"
        f"&sni={server['sni']}&fp={server['fingerprint']}"
        f"&pbk={server['public_key']}&sid={server['short_id']}"
        f"&type=tcp&headerType=none#{label}"
    )


def import_existing_clients() -> int:
    from admin.users import add_user, get_user

    config = read_xray_config()
    inbound = get_inbound(config)
    clients = inbound.get("settings", {}).get("clients", [])
    imported = 0
    for index, client in enumerate(clients, start=1):
        uuid = client["id"]
        name = client.get("email") or ("admin" if len(clients) == 1 else f"user-{index}")
        if get_user(uuid) or get_user(name):
            continue
        add_user(name, uuid, note="migrated from xray")
        imported += 1
    return imported
