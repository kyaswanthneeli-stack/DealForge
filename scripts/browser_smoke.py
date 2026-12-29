"""Opt-in Chromium layout and autosave test; starts an isolated demo database."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8010"


def main():
    with tempfile.TemporaryDirectory(prefix="dealforge-browser-") as temporary:
        env = {
            **os.environ,
            "JWT_SECRET": "isolated-browser-test-secret-not-for-production",
            "DEMO_SEED": "false",
            "PUBLIC_REGISTRATION": "true",
            "PUBLIC_DEMO": "true",
            "DATABASE_URL": f"sqlite:///{temporary}/browser.db",
            "LLM_API_KEY": "",
        }
        backend = ROOT / "backend"
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=backend,
            env=env,
            check=True,
        )
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "dealforge.main:app", "--port", "8010"],
            cwd=backend,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(50):
                try:
                    if httpx.get(
                        BASE + "/api/health", timeout=1, trust_env=False
                    ).is_success:
                        break
                except httpx.RequestError:
                    time.sleep(0.3)
            else:
                raise RuntimeError("Local application did not become healthy.")
            with sync_playwright() as p:
                options = {"headless": True, "args": ["--no-sandbox"]}
                if os.environ.get("BROWSER_EXECUTABLE"):
                    options["executable_path"] = os.environ["BROWSER_EXECUTABLE"]
                browser = p.chromium.launch(**options)
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(BASE)
                checks = []
                for width in [1440, 1280, 768, 390]:
                    page.set_viewport_size({"width": width, "height": 900})
                    page.get_by_role("heading", name="Sign in", exact=True).wait_for()
                    checks.append({"screen": "Sign in", "width": width,
                                   "overflow": page.evaluate("document.documentElement.scrollWidth > innerWidth")})
                    page.get_by_role("button", name="Create account", exact=True).click()
                    page.get_by_role("heading", name="Create account", exact=True).wait_for()
                    checks.append({"screen": "Create account", "width": width,
                                   "overflow": page.evaluate("document.documentElement.scrollWidth > innerWidth")})
                    page.get_by_role("button", name="Sign in", exact=True).click()
                page.set_viewport_size({"width": 1440, "height": 900})
                page.get_by_role("button", name="Create account", exact=True).click()
                page.get_by_label("Full name").fill("Workspace Reviewer")
                page.get_by_label("Workspace name").fill("Browser Review")
                page.get_by_label("Email address").fill("reviewer@example.test")
                page.get_by_label("Password", exact=False).fill("test-only-review-password")
                page.get_by_role("button", name="Create account", exact=True).click()
                page.get_by_role("heading", name="Overview", exact=True).wait_for()
                assert page.get_by_text("Browser Review", exact=True).count() > 0
                page.get_by_role("button", name="Sign out", exact=True).click()
                page.get_by_label("Email address").fill("reviewer@example.test")
                page.get_by_label("Password", exact=True).fill("test-only-review-password")
                page.get_by_role("button", name="Sign in", exact=True).click()
                page.get_by_role("heading", name="Overview", exact=True).wait_for()
                page.get_by_role("button", name="Sign out", exact=True).click()
                page.get_by_role("button", name="Demo login", exact=True).click()
                page.get_by_role("heading", name="Overview", exact=True).wait_for()
                page.get_by_text("Demo data", exact=True).wait_for()
                page.get_by_role("button", name="Settings", exact=True).click()
                page.get_by_text("of 10 generations", exact=True).wait_for()
                assert page.get_by_text("Model connection", exact=True).count() == 0
                assert page.get_by_text("Configure LLM_API_KEY", exact=False).count() == 0
                headers = {
                    "Authorization": "Bearer "
                    + page.evaluate("sessionStorage.getItem('df_token')")
                }
                proposals = httpx.get(
                    BASE + "/api/proposals", headers=headers, trust_env=False
                ).json()
                rooms = httpx.get(
                    BASE + "/api/rooms", headers=headers, trust_env=False
                ).json()
                proposal = next(p for p in proposals if p["status"] == "Draft")
                room = next(r for r in rooms if r["status"] == "Published")
                paths = {
                    "Overview": "#overview",
                    "Deals": "#deals",
                    "Proposals": "#proposals",
                    "DealRooms": "#rooms",
                    "Agent Operations": "#agents",
                    "Analytics": "#analytics",
                    "Settings": "#settings",
                    "Proposal Studio": f"#proposals/{proposal['id']}",
                }
                for width in [1440, 1280, 768, 390]:
                    page.set_viewport_size({"width": width, "height": 900})
                    for name, path in paths.items():
                        page.goto(BASE + "/" + path)
                        page.get_by_role(
                            "heading",
                            name=proposal["title"]
                            if name == "Proposal Studio"
                            else name,
                            exact=True,
                        ).wait_for()
                        checks.append(
                            {
                                "screen": name,
                                "width": width,
                                "overflow": page.evaluate(
                                    "document.documentElement.scrollWidth > innerWidth"
                                ),
                            }
                        )
                    page.goto(BASE + "/room/" + room["token"])
                    page.locator(".client-cover h1").wait_for()
                    checks.append(
                        {
                            "screen": "Client DealRoom",
                            "width": width,
                            "overflow": page.evaluate(
                                "document.documentElement.scrollWidth > innerWidth"
                            ),
                        }
                    )
                page.set_viewport_size({"width": 1440, "height": 900})
                page.goto(BASE + "/#deals/0")
                page.get_by_role("heading", name="Create deal", exact=True).wait_for()
                page.get_by_label("Deal name").fill("Browser verification")
                page.get_by_label("Client company").fill("Browser QA")
                page.get_by_label("Requirements and context").fill("Test requirements")
                page.get_by_role("button", name="Create deal", exact=True).click()
                page.get_by_role("button", name="Create blank proposal").click()
                page.get_by_role("textbox", name="Executive summary", exact=True).fill(
                    "Browser-tested autosave."
                )
                page.wait_for_timeout(2500)
                page.reload()
                assert (
                    page.get_by_role(
                        "textbox", name="Executive summary", exact=True
                    ).input_value()
                    == "Browser-tested autosave."
                )
                browser.close()
                print(
                    json.dumps(
                        {
                            "layouts": checks,
                            "browser_errors": errors,
                            "autosave": "passed",
                            "registration": "passed",
                            "sign_in": "passed",
                            "demo_login": "passed",
                        },
                        indent=2,
                    )
                )
                assert not any(check["overflow"] for check in checks)
                assert not errors
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
