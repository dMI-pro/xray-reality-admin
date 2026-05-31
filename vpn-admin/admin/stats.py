import io
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import qrcode

from admin.config import DATA_DIR, XRAY_CONFIG, traffic_billing_mode, traffic_interface, traffic_limit_gb
from admin.xray import extract_server_settings

TRAFFIC_COUNTER_PATH = DATA_DIR / "traffic_counter.json"


def make_qr_png(link: str) -> bytes:
    qr = qrcode.QRCode(box_size=8, border=2)
    qr.add_data(link)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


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


def _load_traffic_counter() -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if TRAFFIC_COUNTER_PATH.exists():
        return json.loads(TRAFFIC_COUNTER_PATH.read_text(encoding="utf-8"))
    return {}


def _save_traffic_counter(data: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    TRAFFIC_COUNTER_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _billable_bytes(rx_bytes: int, tx_bytes: int) -> int:
    if traffic_billing_mode() == "total":
        return rx_bytes + tx_bytes
    return tx_bytes


def get_monthly_traffic_bytes(rx_bytes: int, tx_bytes: int) -> int:
    """Monthly usage since panel install or month start (delta-based, not cumulative since reboot)."""
    period = datetime.now(timezone.utc).strftime("%Y-%m")
    current = _billable_bytes(rx_bytes, tx_bytes)
    counter = _load_traffic_counter()

    if not counter or counter.get("period") != period:
        counter = {
            "period": period,
            "monthly_bytes": 0,
            "last_billable": current,
            "billing_mode": traffic_billing_mode(),
        }
        _save_traffic_counter(counter)
        return 0

    last_billable = int(counter.get("last_billable", current))
    monthly_bytes = int(counter.get("monthly_bytes", 0))

    if current < last_billable:
        monthly_bytes += current
    else:
        monthly_bytes += current - last_billable

    counter.update(
        {
            "period": period,
            "monthly_bytes": monthly_bytes,
            "last_billable": current,
            "billing_mode": traffic_billing_mode(),
        }
    )
    _save_traffic_counter(counter)
    return monthly_bytes


def get_network_traffic() -> dict[str, Any]:
    iface = _detect_main_iface()
    rx_bytes, tx_bytes = _read_iface_bytes(iface)
    billing = traffic_billing_mode()
    monthly_bytes = get_monthly_traffic_bytes(rx_bytes, tx_bytes)
    limit_gb = traffic_limit_gb()
    limit_bytes = limit_gb * 1024**3
    used_percent = round((monthly_bytes / limit_bytes) * 100, 2) if limit_bytes else 0.0
    remaining_bytes = max(limit_bytes - monthly_bytes, 0)

    quota_class = "ok"
    if used_percent >= 90:
        quota_class = "bad"
    elif used_percent >= 75:
        quota_class = "warn"

    billing_label = "исходящий" if billing == "outgoing" else "входящий + исходящий"
    monthly_label = f"Исходящий ({iface})" if billing == "outgoing" else f"Всего ({iface})"

    return {
        "interface": iface,
        "billing_mode": billing,
        "billing_label": billing_label,
        "monthly_label": monthly_label,
        "rx_bytes": rx_bytes,
        "tx_bytes": tx_bytes,
        "monthly_bytes": monthly_bytes,
        "monthly_human": format_bytes(monthly_bytes),
        "limit_gb": limit_gb,
        "limit_human": f"{limit_gb} GB",
        "remaining_human": format_bytes(remaining_bytes),
        "used_percent": used_percent,
        "quota_class": quota_class,
        "quota_display": f"{format_bytes(monthly_bytes)} / {limit_gb} GB ({used_percent}%)",
        "quota_short": f"{format_bytes(monthly_bytes)} из {limit_gb} GB",
        "rx_human": format_bytes(rx_bytes),
        "tx_human": format_bytes(tx_bytes),
        "since_boot_incoming": format_bytes(rx_bytes),
        "since_boot_outgoing": format_bytes(tx_bytes),
        "since_boot_detail": f"↓ {format_bytes(rx_bytes)} in / ↑ {format_bytes(tx_bytes)} out (с перезагрузки VPS, справочно)",
    }


def get_server_status() -> dict[str, Any]:
    server = extract_server_settings()
    traffic = get_network_traffic()

    mem_line = _run(["free", "-h"]).splitlines()[1].split()
    disk_line = _run(["df", "-h", "/"]).splitlines()[-1].split()
    xray_state = _run(["systemctl", "is-active", "xray"])
    uptime = _run(["uptime", "-p"]).replace("up ", "")
    bbr = _run(["sysctl", "-n", "net.ipv4.tcp_congestion_control"])
    port_listen = "443" in _run(["ss", "-tln"])

    return {
        "server_ip": server["server_ip"],
        "xray_active": xray_state == "active",
        "xray_state": xray_state,
        "port_open": port_listen,
        "uptime": uptime,
        "memory": f"{mem_line[2]} used / {mem_line[1]} total",
        "disk": f"{disk_line[2]} used / {disk_line[1]} total ({disk_line[4]} full)",
        "traffic": traffic,
        "traffic_quota_short": traffic["quota_short"],
        "bbr": bbr,
        "sni": server["sni"],
        "port": server["port"],
        "config_path": str(XRAY_CONFIG),
    }
