"""Page Voice: does the quiet sound for the headphones play right now (core/stay_awake.py), and a try he can hear."""
from __future__ import annotations

from core import stay_awake


def get(app, req):
    return {"state": stay_awake.state()}


def post(app, req):
    """{try: true}"""
    if not stay_awake.loud(app.base):
        raise ValueError("Windows has no sound output right now.")
    return {"state": stay_awake.state()}


ROUTES = {("GET", "/api/awake"): get, ("POST", "/api/awake"): post}
