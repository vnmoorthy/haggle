"""Publish the web app on Vercel with its settings: python deploy_web.py"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from deploy import setting

WEB = Path(__file__).parent / "web"
SETTINGS = ("BAND_WEB_DESK_KEY", "BAND_WEB_DESK_ID", "BAND_BUYER_ID", "BAND_SELLER_ID", "BAND_BUYER_ROOM", "BAND_SELLER_ROOM", "BAND_MARKET_ROOM", "STAGE_PIN")


def vercel(*args: str, secret: str = None) -> str:
    done = subprocess.run(["vercel", *args], cwd=WEB, input=secret, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"vercel {args[0]} {args[1] if len(args) > 1 else ''} failed: {done.stderr[-400:]}")
    return done.stdout.strip()


if __name__ == "__main__":
    missing = [s for s in SETTINGS if not setting(s)]
    if missing:
        sys.exit(f"Missing from .env: {', '.join(missing)}. Run python deploy.py band-room first.")
    if not (WEB / ".vercel/project.json").exists():
        vercel("link", "--yes", "--project", "haggle-space")
    with ThreadPoolExecutor(4) as pool:  # values go in through stdin, so they never show up in a command
        list(pool.map(lambda s: vercel("env", "add", s, "production", "--force", secret=setting(s)), SETTINGS))
    print(vercel("deploy", "--prod", "--yes"))
