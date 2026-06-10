from typing import Optional

from admin.users import add_user, delete_user, get_user, list_users, set_enabled
from admin.xray import (
    build_platform_links,
    build_vless_link,
    extract_server_settings,
    generate_uuid,
    restart_xray,
    sync_active_clients,
)


class UserExistsError(Exception):
    pass


class UserNotFoundError(Exception):
    pass


def refresh_xray() -> tuple[bool, str]:
    users = list_users(include_disabled=True)
    sync_active_clients(users)
    return restart_xray()


def create_user(name: str, note: str = "") -> dict:
    name = name.strip()
    if not name:
        raise ValueError("Name is required")
    if get_user(name):
        raise UserExistsError(f"User '{name}' already exists")

    uuid = generate_uuid()
    user = add_user(name, uuid, note=note, enabled=True)
    ok, message = refresh_xray()
    user["xray_restarted"] = ok
    user["xray_message"] = message
    user["link"] = build_vless_link(user)
    return user


def disable_user(identifier: str) -> dict:
    user = set_enabled(identifier, False)
    if not user:
        raise UserNotFoundError(identifier)
    ok, message = refresh_xray()
    user["xray_restarted"] = ok
    user["xray_message"] = message
    return user


def enable_user(identifier: str) -> dict:
    user = set_enabled(identifier, True)
    if not user:
        raise UserNotFoundError(identifier)
    ok, message = refresh_xray()
    user["xray_restarted"] = ok
    user["xray_message"] = message
    user["link"] = build_vless_link(user)
    return user


def remove_user(identifier: str) -> dict:
    user = get_user(identifier)
    if not user:
        raise UserNotFoundError(identifier)
    delete_user(identifier)
    ok, message = refresh_xray()
    return {"deleted": user, "xray_restarted": ok, "xray_message": message}


def get_user_link(identifier: str) -> Optional[dict]:
    user = get_user(identifier)
    if not user:
        return None
    from admin.stats import get_server_status

    server_status = get_server_status([user])
    traffic = server_status["traffic"]["user_traffic"].get(user["name"], {})
    server = extract_server_settings()
    links = build_platform_links(user, server)
    return {
        **user,
        "link": links["default"],
        "links": links,
        "server": server,
        "traffic_human": traffic.get("monthly_human", "0 B"),
        "traffic_bytes": int(traffic.get("monthly_bytes", 0)),
    }


def dashboard_data() -> dict:
    users = list_users(include_disabled=True)
    active = [u for u in users if u["enabled"]]
    disabled = [u for u in users if not u["enabled"]]
    from admin.stats import get_server_status

    server = get_server_status(users)
    user_traffic = server["traffic"].get("user_traffic", {})
    for user in users:
        traffic = user_traffic.get(user["name"], {})
        user["traffic_human"] = traffic.get("monthly_human", "0 B")
        user["traffic_bytes"] = int(traffic.get("monthly_bytes", 0))

    return {
        "users": users,
        "active_count": len(active),
        "disabled_count": len(disabled),
        "total_count": len(users),
        "server": server,
        "settings": extract_server_settings(),
    }
