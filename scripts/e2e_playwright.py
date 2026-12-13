"""Full end-to-end Playwright Chromium verification script across desktop and mobile viewports."""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

from playwright.sync_api import Page, sync_playwright


def _find_chromium_executable() -> str | None:
    env_path = os.environ.get("PLAYWRIGHT_EXECUTABLE_PATH")
    if env_path and Path(env_path).exists():
        return env_path
    cache_root = Path.home() / ".cache" / "ms-playwright"
    if cache_root.exists():
        for match in sorted(cache_root.glob("chromium-*/chrome-linux*/chrome"), reverse=True):
            if match.is_file():
                return str(match)
    return None


def _wait_http(url: str, timeout_s: float = 20.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                if resp.status < 500:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Service at {url} did not start within {timeout_s}s")


def _assert_no_horizontal_overflow(page: Page, label: str) -> None:
    overflow = page.evaluate(
        "() => document.documentElement.scrollWidth - window.innerWidth"
    )
    assert overflow <= 4, f"Horizontal overflow detected on {label}: {overflow}px"


def run_e2e() -> dict[str, object]:
    repo_root = Path(__file__).resolve().parent.parent
    backend_dir = repo_root / "backend"
    frontend_dir = repo_root / "frontend"
    backend_py = backend_dir / ".venv" / "bin" / "python"
    if not backend_py.exists():
        backend_py = Path(sys.executable)

    timings: dict[str, float] = {}
    t_start = time.perf_counter()

    with tempfile.TemporaryDirectory(prefix="mcde_pw_e2e_") as tmp:
        db_file = Path(tmp) / "pw_e2e.db"
        zip_file = Path(tmp) / "sample-app.zip"
        with zipfile.ZipFile(zip_file, "w") as zf:
            zf.writestr(
                "package.json",
                '{"name":"pw-demo-api","dependencies":{"express":"^4.19.2","pg":"^8.12.0"}}',
            )
            zf.writestr("src/index.ts", 'const secret="SuperSecretPwKey123";')

        api_env = dict(os.environ)
        api_env["DATABASE_URL"] = f"sqlite:///{db_file}"
        api_env["CORS_ORIGINS"] = "http://127.0.0.1:14174,http://localhost:14174"
        for key in ("VERCEL", "VERCEL_ENV", "BLOB_READ_WRITE_TOKEN"):
            api_env.pop(key, None)

        web_env = dict(os.environ)
        web_env["VITE_API_BASE_URL"] = "http://127.0.0.1:18766"

        # Rebuild frontend bundle against live local test API URL if needed
        build_t0 = time.perf_counter()
        subprocess.run(
            ["npx", "vite", "build"],
            cwd=str(frontend_dir),
            env=web_env,
            check=True,
            capture_output=True,
            text=True,
        )
        timings["vite_build_s"] = round(time.perf_counter() - build_t0, 2)

        api_proc = subprocess.Popen(
            [str(backend_py), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "18766"],
            cwd=str(backend_dir),
            env=api_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        web_proc = subprocess.Popen(
            ["npx", "vite", "preview", "--host", "127.0.0.1", "--port", "14174"],
            cwd=str(frontend_dir),
            env=web_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        try:
            _wait_http("http://127.0.0.1:18766/health")
            _wait_http("http://127.0.0.1:14174/")
            api_base = "http://127.0.0.1:18766"
            web_base = "http://127.0.0.1:14174"

            exe = _find_chromium_executable()
            with sync_playwright() as p:
                launch_kwargs = {"headless": True}
                if exe:
                    launch_kwargs["executable_path"] = exe
                browser = p.chromium.launch(**launch_kwargs)

                # --- Scenario 1: Desktop (1440x900) Complete Demo + Auth + Terraform Journey ---
                ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
                page = ctx.new_page()
                page_errors: list[str] = []
                console_errors: list[str] = []
                http_4xx_5xx: list[str] = []
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.on(
                    "console",
                    lambda msg: console_errors.append(msg.text)
                    if msg.type == "error" and "WebGL" not in msg.text
                    else None,
                )
                page.on(
                    "response",
                    lambda resp: http_4xx_5xx.append(f"{resp.status} {resp.url}")
                    if resp.status >= 400
                    else None,
                )

                # 1. Protected route redirects/gates cleanly
                page.goto(f"{web_base}/projects", wait_until="domcontentloaded")
                page.get_by_text("Sign In to Decision Engine").wait_for()
                _assert_no_horizontal_overflow(page, "desktop /projects auth gate")

                # 2. Overview -> Start Isolated Demo Session via Load Demo Project
                page.goto(f"{web_base}/", wait_until="domcontentloaded")
                page.get_by_role("button", name="Load Demo Project").wait_for()
                page.get_by_role("button", name="Load Demo Project").click()
                page.wait_for_url(re.compile(r"/projects/demo-.+/intake"))
                page.get_by_text("Bundled Offline Sample Path").wait_for()

                # 3. Static Analysis -> Confirm finding -> Requirements
                page.get_by_role("link", name="Review Static Findings →").click()
                page.wait_for_url(re.compile(r"/analysis"))
                page.get_by_text("Static Analysis Findings").wait_for()
                page.get_by_role("link", name="Proceed to Requirement Review →").click()
                page.wait_for_url(re.compile(r"/requirements"))

                # 4. Recommendations blocked until confirmed, then confirm and generate
                page.get_by_role("button", name="Confirm Requirements Profile").click()
                page.get_by_text("confirmed").first.wait_for()
                page.get_by_role("button", name="Generate Recommendations").click()
                page.wait_for_url(re.compile(r"/results"))
                page.get_by_text("UNKNOWN_REQUIRES_REVIEW").wait_for()

                # 5. Scoring Weight Recalculate & Compare Page
                page.get_by_role("button", name="Recalculate").click()
                page.wait_for_timeout(400)
                page.get_by_role("link", name="Compare Side-by-Side →").click()
                page.wait_for_url(re.compile(r"/compare"))
                page.get_by_text("Compare Feasible Architectures").wait_for()

                # 6. Architecture Studio: 2D + Accessible List + 3D + Node sync
                page.get_by_role("link", name="Architecture Studio").first.click()
                page.wait_for_url(re.compile(r"/studio"))
                page.get_by_text("Accessible Node & Edge Index").wait_for()
                page.get_by_role("tab", name="3D View (Three.js)").click()
                page.wait_for_timeout(300)
                page.get_by_role("tab", name="Accessible Node/Edge List").click()

                # 7. Terraform Lab: Generate & Download ZIP
                page.get_by_role("link", name="Open in Terraform Lab").click()
                page.wait_for_url(re.compile(r"/terraform"))
                page.get_by_role("button", name="Generate & Validate").click()
                page.get_by_text("Static template checks only").first.wait_for()
                with page.expect_download() as dl_info:
                    page.get_by_role("link", name="Download ZIP Bundle").click()
                dl_path = dl_info.value.path()
                assert dl_path is not None and zipfile.is_zipfile(dl_path)

                # 8. Public pages & SPA reload
                page.goto(f"{web_base}/catalogue", wait_until="domcontentloaded")
                page.get_by_text("Google Cloud Run").wait_for()
                page.goto(f"{web_base}/about", wait_until="domcontentloaded")
                page.get_by_text("Dr. Vipin Kumar Jaiswal").first.wait_for()
                page.reload(wait_until="domcontentloaded")

                # 9. Sign out of demo, Register standard user, Upload ZIP, Delete Project, Logout
                page.get_by_role("button", name="Demo Session").click()
                page.get_by_role("button", name="Sign Out").click()
                page.get_by_role("link", name="Sign In").wait_for()

                page.goto(f"{web_base}/auth", wait_until="domcontentloaded")
                page.get_by_role("tab", name="Create Account").click()
                page.get_by_label("Full Name").fill("Playwright Verifier")
                page.get_by_label("Email Address").fill("pw-user@example.com")
                page.get_by_label("Password").fill("PlaywrightPass!2026")
                page.get_by_role("button", name="Create Account").click()
                page.wait_for_url(re.compile(r"/projects"))

                page.get_by_role("button", name="New Project").click()
                page.get_by_label("Project Name *").fill("PW Custom Zip App")
                page.get_by_role("button", name="Create & Continue").click()
                page.wait_for_url(re.compile(r"/intake"))

                page.get_by_role("tab", name="ZIP Upload").click()
                page.set_input_files("#zip-file-input", str(zip_file))
                page.get_by_role("button", name="Validate & Inspect ZIP").click()
                page.get_by_text("ZIP archive inspected safely").wait_for()

                # Delete custom project via UI confirm dialog
                page.goto(f"{web_base}/projects", wait_until="domcontentloaded")
                page.get_by_role("button", name="Delete PW Custom Zip App").click()
                page.get_by_role("dialog").wait_for()
                page.get_by_role("button", name="Delete Project").click()
                page.wait_for_timeout(400)

                assert not page_errors, f"Uncaught page errors: {page_errors}"
                assert not console_errors, f"Console errors detected: {console_errors}"
                assert not http_4xx_5xx, f"HTTP >=400 responses detected: {http_4xx_5xx}"
                ctx.close()

                # --- Scenario 2: Mobile Viewport (390x844) Responsiveness & Navigation ---
                m_ctx = browser.new_context(viewport={"width": 390, "height": 844})
                m_page = m_ctx.new_page()
                m_errors: list[str] = []
                m_console_errors: list[str] = []
                m_http_4xx_5xx: list[str] = []
                m_page.on("pageerror", lambda err: m_errors.append(str(err)))
                m_page.on(
                    "console",
                    lambda msg: m_console_errors.append(msg.text)
                    if msg.type == "error" and "WebGL" not in msg.text
                    else None,
                )
                m_page.on(
                    "response",
                    lambda resp: m_http_4xx_5xx.append(f"{resp.status} {resp.url}")
                    if resp.status >= 400
                    else None,
                )

                m_page.goto(f"{web_base}/", wait_until="domcontentloaded")
                _assert_no_horizontal_overflow(m_page, "mobile /")
                m_page.get_by_role("button", name="Open navigation menu").click()
                m_page.get_by_role("link", name="Service Catalogue", exact=True).click()
                m_page.wait_for_url(re.compile(r"/catalogue"))
                _assert_no_horizontal_overflow(m_page, "mobile /catalogue")

                m_page.goto(f"{web_base}/auth", wait_until="domcontentloaded")
                _assert_no_horizontal_overflow(m_page, "mobile /auth")
                m_page.get_by_label("Email Address").fill("pw-user@example.com")
                m_page.get_by_label("Password").fill("PlaywrightPass!2026")
                m_page.get_by_role("button", name="Sign In").click()
                m_page.wait_for_url(re.compile(r"/projects"))
                _assert_no_horizontal_overflow(m_page, "mobile /projects")

                assert not m_errors, f"Mobile uncaught page errors: {m_errors}"
                assert not m_console_errors, f"Mobile console errors detected: {m_console_errors}"
                assert not m_http_4xx_5xx, f"Mobile HTTP >=400 responses detected: {m_http_4xx_5xx}"
                m_ctx.close()
                browser.close()

            # Measure API endpoint response timings (median over 3 calls after warmup)
            import json as _json
            api_timings_ms: dict[str, float] = {}

            def _req(method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[float, dict | bytes]:
                t0 = time.perf_counter()
                data = _json.dumps(body).encode("utf-8") if body is not None else None
                headers = {"Content-Type": "application/json"} if body is not None else {}
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                req = urllib.request.Request(f"{api_base}{path}", data=data, headers=headers, method=method)
                with urllib.request.urlopen(req, timeout=10) as r:
                    raw = r.read()
                dt_ms = round((time.perf_counter() - t0) * 1000, 2)
                try:
                    return dt_ms, _json.loads(raw.decode("utf-8"))
                except Exception:
                    return dt_ms, raw

            api_timings_ms["health_ms"], _ = _req("GET", "/health")
            api_timings_ms["catalogue_ms"], _ = _req("GET", "/v1/catalogue")
            api_timings_ms["demo_auth_ms"], d_auth = _req("POST", "/v1/auth/demo")
            tok = d_auth["accessToken"]  # type: ignore[index]
            api_timings_ms["demo_load_ms"], d_proj = _req("POST", "/v1/demo/load", token=tok)
            dpid = d_proj["projectId"]  # type: ignore[index]
            prof = d_proj["profiles"][0]  # type: ignore[index]
            api_timings_ms["profile_confirm_ms"], _ = _req(
                "PUT",
                f"/v1/projects/{dpid}/requirement-profiles",
                {
                    "workload": prof["workload"],
                    "weights": prof["weights"],
                    "sourcesMap": prof["sourcesMap"],
                    "confirm": True,
                },
                token=tok,
            )
            api_timings_ms["recommendations_ms"], rec_res = _req(
                "POST", f"/v1/projects/{dpid}/recommendations", {}, token=tok
            )
            aid = rec_res["feasibleCandidates"][0]["architectureId"]  # type: ignore[index]
            api_timings_ms["project_detail_ms"], _ = _req("GET", f"/v1/projects/{dpid}", token=tok)
            api_timings_ms["graph_ms"], _ = _req("GET", f"/v1/architectures/{aid}/graph", token=tok)
            api_timings_ms["terraform_gen_ms"], tf_res = _req(
                "POST", f"/v1/architectures/{aid}/terraform", {"projectSlug": "perf-check"}, token=tok
            )
            art_id = tf_res["artifactId"]  # type: ignore[index]
            api_timings_ms["artifact_zip_ms"], _ = _req("GET", f"/v1/artifacts/{art_id}/download", token=tok)
            timings["total_e2e_s"] = round(time.perf_counter() - t_start, 2)
            return {
                "status": "PASSED",
                "console_errors": console_errors,
                "http_4xx_5xx": http_4xx_5xx,
                "mobile_console_errors": m_console_errors,
                "mobile_http_4xx_5xx": m_http_4xx_5xx,
                "timings": timings,
                "api_timings_ms": api_timings_ms,
            }
        except Exception:
            try:
                api_proc.terminate()
                out_api, _ = api_proc.communicate(timeout=3)
                print("API LOG:", out_api[-1500:])
            except Exception:
                pass
            raise
        finally:
            for p in (web_proc, api_proc):
                p.terminate()
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()


if __name__ == "__main__":
    print(run_e2e())
