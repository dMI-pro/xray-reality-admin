#!/usr/bin/env python3
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for

from admin.config import admin_password, load_env_file, web_port
from admin.service import (
    UserExistsError,
    UserNotFoundError,
    create_user,
    dashboard_data,
    disable_user,
    enable_user,
    get_user_link,
    remove_user,
)
from admin.users import init_db
from admin.stats import make_qr_png
from admin.xray import build_vless_link, import_existing_clients, ensure_stats_config, restart_xray

load_env_file()
app = Flask(__name__)
app.secret_key = __import__("os").environ.get("FLASK_SECRET", "vpn-admin-secret-change-me")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if request.form.get("password") == admin_password():
            session["logged_in"] = True
            return redirect(url_for("dashboard"))
        flash("Wrong password", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    data = dashboard_data()
    return render_template("dashboard.html", data=data)


@app.route("/users")
@login_required
def users_page():
    data = dashboard_data()
    for user in data["users"]:
        user["link"] = build_vless_link(user)
    return render_template("users.html", data=data)


@app.post("/users/add")
@login_required
def users_add():
    name = request.form.get("name", "").strip()
    note = request.form.get("note", "").strip()
    if not name:
        flash("Name is required", "error")
        return redirect(url_for("users_page"))
    try:
        create_user(name, note=note)
        flash(f"User '{name}' created", "success")
        return redirect(url_for("users_detail", identifier=name))
    except UserExistsError as exc:
        flash(str(exc), "error")
    return redirect(url_for("users_page"))


def _redirect_after_user_toggle(identifier: str):
    if request.form.get("next") == "detail":
        return redirect(url_for("users_detail", identifier=identifier))
    return redirect(url_for("users_page"))


@app.post("/users/<identifier>/disable")
@login_required
def users_disable(identifier: str):
    try:
        disable_user(identifier)
        flash("User disabled", "success")
        return _redirect_after_user_toggle(identifier)
    except UserNotFoundError:
        flash("User not found", "error")
    return redirect(url_for("users_page"))


@app.post("/users/<identifier>/enable")
@login_required
def users_enable(identifier: str):
    try:
        enable_user(identifier)
        flash("User enabled", "success")
        return _redirect_after_user_toggle(identifier)
    except UserNotFoundError:
        flash("User not found", "error")
    return redirect(url_for("users_page"))


@app.post("/users/<identifier>/delete")
@login_required
def users_delete(identifier: str):
    try:
        remove_user(identifier)
        flash("User deleted", "success")
        return redirect(url_for("users_page"))
    except UserNotFoundError:
        flash("User not found", "error")
    return redirect(url_for("users_page"))


@app.get("/users/<identifier>")
@login_required
def users_detail(identifier: str):
    import base64

    user = get_user_link(identifier)
    if not user:
        flash("User not found", "error")
        return redirect(url_for("users_page"))
    png = make_qr_png(user["link"])
    qr_data = base64.b64encode(png).decode("ascii")
    return render_template("user_detail.html", user=user, qr_data=qr_data)


@app.get("/users/<identifier>/link")
@login_required
def users_link(identifier: str):
    return redirect(url_for("users_detail", identifier=identifier))


@app.get("/users/<identifier>/qr")
@login_required
def users_qr(identifier: str):
    return redirect(url_for("users_detail", identifier=identifier))


def bootstrap() -> None:
    init_db()
    import_existing_clients()
    if ensure_stats_config():
        restart_xray()


bootstrap()
