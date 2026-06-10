import io
import subprocess
from typing import Any

import qrcode

from admin.config import XRAY_CONFIG
from admin.traffic_stats import format_bytes, get_network_traffic
from admin.xray import extract_server_settings


def make_qr_png(link: str) -> bytes:
    qr = qrcode.QRCode(box_size=8, border=2)
    qr.add_data(link)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def _run(cmd: list[str]) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout.strip()


def get_server_status(users: list[dict] | None = None) -> dict[str, Any]:
    server = extract_server_settings()
    traffic = get_network_traffic(users)

    mem_line = _run(["free", "-h"]).splitlines()[1].split()
    disk_line = _run(["df", "-h", "/"]).splitlines()[-1].split()
    xray_state = _run(["systemctl", "is-active", "xray"])
    uptime = _run(["uptime", "-p"]).replace("up ", "")
    bbr = _run(["sysctl", "-n", "net.ipv4.tcp_congestion_control"])
    port_listen = str(server["port"]) in _run(["ss", "-tln"])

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
