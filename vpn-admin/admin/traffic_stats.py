import fcntl
import json
import subprocess
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from admin.config import DATA_DIR, XRAY_BIN, traffic_billing_mode, traffic_interface, traffic_limit_gb, xray_api_port

TRAFFIC_COUNTER_PATH = DATA_DIR / "traffic_counter.json"
USER_TRAFFIC_PATH = DATA_DIR / "user_traffic.json"


def format_bytes(num: int | float) -> str:
    value = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if value < 1024 or unit == "PB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.2f} {unit}"
        value /= 1024
    return f"{value:.2f} PB"


def _run(cmd: list[str]) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout.strip()


def _detect_main_iface() -> str:
    override = traffic_interface()
    if override:
        return override

    route = _run(["ip", "route", "show", "default"])
    for token in route.split():
        if token == "dev":
            idx = route.split().index("dev")
            return route.split()[idx + 1]

    for line in Path("/proc/net/dev").read_text(encoding="utf-8").splitlines():
        if ":" not in line:
            continue
        name = line.split(":", 1)[0].strip()
        if name and name != "lo":
            return name
    return "eth0"


def _read_iface_bytes(iface: str) -> tuple[int, int]:
    rx_bytes = 0
    tx_bytes = 0
    for line in Path("/proc/net/dev").read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith(f"{iface}:"):
            continue
        stats = line.split(":")[1].split()
        rx_bytes = int(stats[0])
        tx_bytes = int(stats[8])
        break
    return rx_bytes, tx_bytes


def _billable_bytes(rx_bytes: int, tx_bytes: int) -> int:
    if traffic_billing_mode() == "total":
        return rx_bytes + tx_bytes
    return tx_bytes


def _user_billable(uplink: int, downlink: int) -> int:
    if traffic_billing_mode() == "total":
        return uplink + downlink
    return downlink


@contextmanager
def _locked_json(path: Path) -> Iterator[dict[str, Any]]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(path, "a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        handle.seek(0)
        raw = handle.read()
        data: dict[str, Any] = json.loads(raw) if raw.strip() else {}
        yield data
        handle.seek(0)
        handle.truncate()
        handle.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        handle.flush()


def _current_period() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _apply_delta(counter: dict[str, Any], current: int, last_field: str) -> int:
    last = int(counter.get(last_field, current))
    monthly = int(counter.get("monthly_bytes", 0))
    if current < last:
        monthly += current
    else:
        monthly += current - last
    counter[last_field] = current
    counter["monthly_bytes"] = monthly
    return monthly


def get_monthly_iface_bytes(rx_bytes: int, tx_bytes: int) -> int:
    """Monthly VPS interface usage with file locking (safe for multi-worker Gunicorn)."""
    period = _current_period()
    current = _billable_bytes(rx_bytes, tx_bytes)

    with _locked_json(TRAFFIC_COUNTER_PATH) as counter:
        if not counter or counter.get("period") != period:
            counter.clear()
            counter.update(
                {
                    "period": period,
                    "monthly_bytes": 0,
                    "last_billable": current,
                    "billing_mode": traffic_billing_mode(),
                }
            )
            return 0

        if counter.get("billing_mode") != traffic_billing_mode():
            counter.update(
                {
                    "period": period,
                    "monthly_bytes": 0,
                    "last_billable": current,
                    "billing_mode": traffic_billing_mode(),
                }
            )
            return 0

        monthly_bytes = _apply_delta(counter, current, "last_billable")
        counter["period"] = period
        counter["billing_mode"] = traffic_billing_mode()
        return monthly_bytes


def query_xray_stats(pattern: str = "user>>>") -> dict[str, int]:
    cmd = [
        str(XRAY_BIN),
        "api",
        "statsquery",
        f"--server=127.0.0.1:{xray_api_port()}",
    ]
    if pattern:
        cmd.extend(["-pattern", pattern])

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return {}

    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        return {}

    stats: dict[str, int] = {}
    for item in payload.get("stat", []):
        name = item.get("name")
        if not name:
            continue
        stats[name] = int(item.get("value", 0))
    return stats


def _parse_user_stats(raw_stats: dict[str, int]) -> dict[str, dict[str, int]]:
    users: dict[str, dict[str, int]] = {}
    for name, value in raw_stats.items():
        parts = name.split(">>>")
        if len(parts) != 4 or parts[0] != "user" or parts[2] != "traffic":
            continue
        email, direction = parts[1], parts[3]
        if direction not in ("uplink", "downlink"):
            continue
        users.setdefault(email, {"uplink": 0, "downlink": 0})[direction] = value
    return users


def sync_user_traffic(users: list[dict]) -> dict[str, dict[str, Any]]:
    """Update persisted monthly counters from Xray stats and return display data."""
    period = _current_period()
    raw_stats = query_xray_stats("user>>>")
    live_stats = _parse_user_stats(raw_stats)
    known_names = {user["name"] for user in users}
    display: dict[str, dict[str, Any]] = {}

    with _locked_json(USER_TRAFFIC_PATH) as store:
        if store.get("period") != period:
            store.clear()
            store["period"] = period
            store["users"] = {}

        stored_users: dict[str, Any] = store.setdefault("users", {})

        for name in known_names:
            live = live_stats.get(name, {"uplink": 0, "downlink": 0})
            uplink = int(live.get("uplink", 0))
            downlink = int(live.get("downlink", 0))
            current = _user_billable(uplink, downlink)

            user_store = stored_users.setdefault(
                name,
                {"monthly_bytes": 0, "last_uplink": uplink, "last_downlink": downlink},
            )

            last_uplink = int(user_store.get("last_uplink", uplink))
            last_downlink = int(user_store.get("last_downlink", downlink))
            last_current = _user_billable(last_uplink, last_downlink)
            monthly = int(user_store.get("monthly_bytes", 0))

            if uplink < last_uplink or downlink < last_downlink:
                monthly += current
            else:
                monthly += max(current - last_current, 0)

            user_store["monthly_bytes"] = monthly
            user_store["last_uplink"] = uplink
            user_store["last_downlink"] = downlink

            display[name] = {
                "monthly_bytes": monthly,
                "monthly_human": format_bytes(monthly),
                "live_uplink": uplink,
                "live_downlink": downlink,
            }

        for name in list(stored_users.keys()):
            if name not in known_names:
                del stored_users[name]

        store["period"] = period

    return display


def get_vpn_monthly_bytes(user_traffic: dict[str, dict[str, Any]] | None = None) -> int:
    if user_traffic is None:
        return 0
    return sum(int(item.get("monthly_bytes", 0)) for item in user_traffic.values())


def get_network_traffic(users: list[dict] | None = None) -> dict[str, Any]:
    iface = _detect_main_iface()
    rx_bytes, tx_bytes = _read_iface_bytes(iface)
    billing = traffic_billing_mode()

    user_traffic = sync_user_traffic(users or []) if users is not None else {}
    vpn_monthly_bytes = get_vpn_monthly_bytes(user_traffic)
    iface_monthly_bytes = get_monthly_iface_bytes(rx_bytes, tx_bytes)

    monthly_bytes = vpn_monthly_bytes if user_traffic else iface_monthly_bytes
    monthly_source = "vpn" if user_traffic else "interface"
    quota_bytes = iface_monthly_bytes if user_traffic else monthly_bytes

    limit_gb = traffic_limit_gb()
    limit_bytes = limit_gb * 1024**3
    used_percent = round((quota_bytes / limit_bytes) * 100, 2) if limit_bytes else 0.0
    remaining_bytes = max(limit_bytes - quota_bytes, 0)

    quota_class = "ok"
    if used_percent >= 90:
        quota_class = "bad"
    elif used_percent >= 75:
        quota_class = "warn"

    billing_label = "исходящий" if billing == "outgoing" else "входящий + исходящий"
    monthly_label = "VPN, исходящий" if billing == "outgoing" else "VPN, всего"

    return {
        "interface": iface,
        "billing_mode": billing,
        "billing_label": billing_label,
        "monthly_label": monthly_label,
        "monthly_source": monthly_source,
        "rx_bytes": rx_bytes,
        "tx_bytes": tx_bytes,
        "monthly_bytes": monthly_bytes,
        "monthly_human": format_bytes(monthly_bytes),
        "vpn_monthly_bytes": vpn_monthly_bytes,
        "vpn_monthly_human": format_bytes(vpn_monthly_bytes),
        "iface_monthly_bytes": iface_monthly_bytes,
        "iface_monthly_human": format_bytes(iface_monthly_bytes),
        "limit_gb": limit_gb,
        "limit_human": f"{limit_gb} GB",
        "remaining_human": format_bytes(remaining_bytes),
        "used_percent": used_percent,
        "quota_class": quota_class,
        "quota_display": f"{format_bytes(quota_bytes)} / {limit_gb} GB ({used_percent}%)",
        "quota_short": f"{format_bytes(quota_bytes)} из {limit_gb} GB",
        "rx_human": format_bytes(rx_bytes),
        "tx_human": format_bytes(tx_bytes),
        "since_boot_incoming": format_bytes(rx_bytes),
        "since_boot_outgoing": format_bytes(tx_bytes),
        "since_boot_detail": f"↓ {format_bytes(rx_bytes)} in / ↑ {format_bytes(tx_bytes)} out (с перезагрузки VPS, справочно)",
        "user_traffic": user_traffic,
    }
