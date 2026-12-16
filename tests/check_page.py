"""The pre-push checks for the page, as one script.

Run:  .venv/bin/python tests/check_page.py

Serves a copy of the site from a subfolder (as GitHub Pages does) and opens it in
headless Chromium at 1200 px:
  1. default config: every sound loads; page measurements match Python's;
     ?dev shows the bank switch and loads banks b and c; phone layout and tap feedback
  2. extended config: sixth concept, third taste with hex accent, a missing file,
     a confirm-only concept
  3. truncated sounds.json: error shown with line and column
  4. password screen: locked until the right password, then remembered
Screenshots go to tests/out/. Exit code 0 means all checks passed.
"""
import functools, hashlib, http.server, json, re, shutil, socket, sys, tempfile, threading, wave
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "out"
SITE_FILES = ["index.html", "sounds.json", ".nojekyll", "sounds", "submission"]
SUB = "car-ui-sounds"
failures = []


def check(ok, label):
    print(("  ok    " if ok else "  FAIL  ") + label)
    if not ok:
        failures.append(label)


# ---------- reference measurements (same maths as measure() in index.html) ----------
def py_measure(path):
    with wave.open(str(path)) as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    if sw != 2:
        return None
    x = np.frombuffer(raw, "<i2").astype(np.float64).reshape(-1, ch).mean(axis=1) / 32768
    peak = np.abs(x).max()
    above = np.nonzero(np.abs(x) > 0.1 * peak)[0]
    ms20 = round(above[-1] / sr * 1000)
    N = 1
    while N < len(x) and N < 65536:
        N <<= 1
    p = np.abs(np.fft.fft(x[:N], N)) ** 2
    k = np.arange(1, N // 2)
    centroid = (p[k] * k * sr / N).sum() / p[k].sum()
    return ms20, centroid


# ---------- serving ----------
def make_site(tmp, name, mutate=None):
    root = Path(tmp) / name
    site = root / SUB
    site.mkdir(parents=True)
    for f in SITE_FILES:
        src = ROOT / f
        (shutil.copytree if src.is_dir() else shutil.copy)(src, site / f)
    # The real password stays out of the tests: drop it, and test the screen with its own password.
    cfg_text = (site / "sounds.json").read_text()
    (site / "sounds.json").write_text(re.sub(r'\n  "password_sha256": "[0-9a-f]*",', "", cfg_text))
    if mutate:
        mutate(site)
    return root


def serve(root):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    handler = functools.partial(QuietHandler, directory=str(root))
    httpd = Server(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{port}/{SUB}/"


class Server(http.server.ThreadingHTTPServer):
    # The default backlog of 5 makes Chromium's parallel sound fetches fail at random
    # with ERR_CONNECTION_RESET on macOS. Not a page bug; GitHub Pages is unaffected.
    request_queue_size = 64


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def open_page(browser, url, shot):
    page = browser.new_page(viewport={"width": 1200, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_function(
        "() => !document.getElementById('loadmsg').textContent.startsWith('Loading')", timeout=20000)
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT / shot), full_page=True)
    return page, errors


# ---------- config variants ----------
def extended(site):
    cfg = json.loads((site / "sounds.json").read_text())
    fut, org = cfg["tastes"]
    fut["concepts"].append({"name": "Extra", "idea": "Sixth concept.",
                            "confirm": "sounds/futuristic_1_step_confirm.wav",
                            "cancel": "sounds/does_not_exist.wav"})
    cfg["tastes"].append({"label": "Hybrid", "accent": "#7a4fd0", "shape": "round",
                          "concepts": [{"name": "Solo", "idea": "Confirm only.",
                                        "confirm": {"file": "sounds/organic_1_wood_confirm.wav", "gain_db": -3}}]})
    (site / "sounds.json").write_text(json.dumps(cfg, indent=2))


TEST_PW = "test-pass"


def protected(site):
    text = (site / "sounds.json").read_text()
    h = hashlib.sha256(TEST_PW.encode()).hexdigest()
    (site / "sounds.json").write_text(text.replace("{\n", '{\n  "password_sha256": "%s",\n' % h, 1))


def truncated(site):
    text = (site / "sounds.json").read_text()
    (site / "sounds.json").write_text(text[: len(text) // 2])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((ROOT / "sounds.json").read_text())
    files = set()
    for t in cfg["tastes"]:
        for c in t["concepts"]:
            for role in ("confirm", "cancel"):
                e = c.get(role)
                if e:
                    files.add(e if isinstance(e, str) else e["file"])

    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch()

        print("1. default config")
        httpd, url = serve(make_site(tmp, "default"))
        page, errors = open_page(browser, url, "1_default.png")
        msg = page.inner_text("#loadmsg")
        check(msg == "", f"no load message when all {len(files)} sounds load: {msg!r}")
        js = page.evaluate("() => Object.fromEntries(Object.entries(sounds).map(([k,s]) => [k,[s.state,s.ms20,s.centroid]]))")
        for f in sorted(files):
            ref = py_measure(ROOT / f)
            state, ms20, cen = js.get(f, [None, None, None])
            if ref is None:
                check(state == "ready", f"{f}: {state} (not 16-bit, measurement not compared)")
                continue
            ok = state == "ready" and abs(ms20 - ref[0]) <= 1 and abs(cen - ref[1]) / ref[1] < 0.005
            check(ok, f"{f}: page {ms20} ms / {cen:.0f} Hz, python {ref[0]} ms / {ref[1]:.0f} Hz"
                  if state == "ready" else f"{f}: {state}")
        page.keyboard.press("Escape"); page.wait_for_timeout(300)
        last = page.inner_text("#last")
        check(" ms · centre " in last and last.endswith(" kHz"), f"last played shows measurements: {last!r}")
        check(page.locator("#brief").count() == 0, "no brief panel")
        idea = [page.inner_text("#idea-name"), page.inner_text("#idea-text")]
        check(idea[0] == "Step" and idea[1].startswith("Two FM notes"), f"idea of the selected concept: {idea}")
        page.keyboard.press("2"); page.wait_for_timeout(100)
        check(page.inner_text("#idea-name") == "Glass", "idea follows the concept")
        page.keyboard.press("1")
        check(page.inner_text("#notes-title") == "Design rules for all concepts", "notes heading")
        wide = page.evaluate("""() => [...document.querySelectorAll('.pane button, .pane h2')].filter(e =>
            e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().right > e.closest('.pane').getBoundingClientRect().right).map(e => e.textContent)""")
        check(not wide, f"nothing sticks out of its pane: {wide}")
        check(not errors, f"no script errors {errors or ''}")

        check(page.locator("#devbar").is_hidden(), "no bank switch without ?dev")
        n = page.evaluate("() => Object.keys(sounds).length")
        check(n == len(files), f"normal view loads only the concepts' own sounds ({n} files)")
        own = page.evaluate("() => Object.keys(sounds)")
        check(all(f.startswith("submission/") for f in own), "normal view plays the submission folder")

        print("1a. dev view (?dev)")
        dev, dev_errors = open_page(browser, url + "?dev", "1_dev.png")
        bank_files = set(files)
        for t in cfg["tastes"]:
            for c in t["concepts"]:
                for b in (c.get("banks") or {}).values():
                    for e in b.values():
                        bank_files.add(e if isinstance(e, str) else e["file"])
        msg = dev.inner_text("#loadmsg")
        check(msg == "", f"all {len(bank_files)} bank files load: {msg!r}")
        check(dev.locator("#devbar").is_visible() and dev.locator("#banks button").count() == 3, "bank switch with three banks")
        dev.keyboard.press("b"); dev.wait_for_timeout(100)
        check(dev.inner_text("#tabs .tab .num >> nth=0") == "f1b", "B key selects bank b, tab shows f1b")
        dev.keyboard.press("Escape"); dev.wait_for_timeout(300)
        last = dev.inner_text("#last")
        check(last.startswith("f1b cancel · ") and last.endswith(" kHz"), f"last played names the sound: {last!r}")
        dev.keyboard.press("c"); dev.keyboard.press("2"); dev.keyboard.press("Enter"); dev.wait_for_timeout(300)
        check(dev.inner_text("#last").startswith("f2c confirm · "), f"bank c, concept 2: {dev.inner_text('#last')!r}")
        dev.click("#btn-cancel"); dev.wait_for_timeout(200)
        dev.keyboard.press("Enter"); dev.wait_for_timeout(300)
        check(" confirm · " in dev.inner_text("#last"), f"Enter confirms after a click on Cancel: {dev.inner_text('#last')!r}")
        dev.click("#tabs .tab >> nth=2"); dev.keyboard.press("Enter"); dev.wait_for_timeout(300)
        check(dev.inner_text("#last").startswith("f3c confirm · "), f"Enter confirms after a click on a tab: {dev.inner_text('#last')!r}")
        dev.focus("#btn-cancel"); dev.keyboard.press("Shift+Tab"); dev.keyboard.press("Tab"); dev.keyboard.press("Enter"); dev.wait_for_timeout(300)
        check(" cancel · " in dev.inner_text("#last"), f"Enter on Cancel reached with Tab activates Cancel: {dev.inner_text('#last')!r}")
        dev.keyboard.press("t"); dev.wait_for_timeout(100)
        check(dev.inner_text("#tabs .tab .num >> nth=0") == "o1c", f"organic prefix: {dev.inner_text('#tabs .tab .num >> nth=0')!r}")
        check(not dev_errors, f"no script errors in dev view {dev_errors or ''}")

        print("1c. language")
        page.click("#lang button[data-lang=ja]"); page.wait_for_timeout(200)
        page.screenshot(path=str(OUT / "1_ja.png"), full_page=True)
        ja = [page.inner_text("#title"), page.inner_text("#btn-cancel"), page.inner_text("#tabs .tab .nm >> nth=0"), page.evaluate("document.documentElement.lang")]
        check(ja == ["確定音とキャンセル音のコンセプト", "キャンセル", "ステップ", "ja"], f"Japanese: {ja}")
        check(page.inner_text("#idea-text").startswith("2つの FM 音"), f"idea in Japanese: {page.inner_text('#idea-text')!r}")
        page.keyboard.press("Escape"); page.wait_for_timeout(300)
        check("スペクトル重心" in page.inner_text("#last"), f"last played in Japanese: {page.inner_text('#last')!r}")
        page.reload(); page.wait_for_function("() => document.documentElement.lang === 'ja'", timeout=5000)
        check(page.inner_text("#btn-confirm") == "確定", "language is kept after a reload")
        page.click("#lang button[data-lang=en]"); page.wait_for_timeout(200)
        check(page.inner_text("#btn-confirm") == "Confirm" and page.inner_text("#title").startswith("Confirm and cancel"), "back to English")
        check(not errors, f"no script errors after language switches {errors or ''}")

        print("1b. phone, 390 px with touch")
        phone = browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        phone.goto(url)
        phone.wait_for_function("() => !document.getElementById('loadmsg').textContent.startsWith('Loading')", timeout=20000)
        phone.screenshot(path=str(OUT / "1_phone.png"), full_page=True)
        fits = phone.evaluate("""() => { const s = document.querySelector('.screen').getBoundingClientRect(),
            d = document.getElementById('dialog').getBoundingClientRect(); return d.bottom <= s.bottom && d.right <= s.right; }""")
        check(fits, "dialog fits inside the screen")
        phone.locator("#btn-confirm").scroll_into_view_if_needed()
        box = phone.locator("#btn-confirm").bounding_box()
        phone.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        cls = phone.get_attribute("#btn-confirm", "class") or ""
        check("pressed" in cls.split(), f"tapped button shows pressed look (class {cls!r})")
        phone.wait_for_timeout(400)
        check("pressed" not in (phone.get_attribute("#btn-confirm", "class") or ""), "pressed look clears after tap")
        httpd.shutdown()

        print("2. extended config")
        httpd, url = serve(make_site(tmp, "extended", extended))
        page, errors = open_page(browser, url, "2_extended.png")
        msg = page.inner_text("#loadmsg")
        check(msg.endswith("Not found or unreadable: sounds/does_not_exist.wav"),
              f"only the planted missing file reported: {msg!r}")
        check(page.locator("#seg button").count() == 3, "three tastes on the switch")
        check(page.locator("#tabs [role=tab], #tabs button").count() == 6, "six concept tabs in first taste")
        page.keyboard.press("t"); page.keyboard.press("t"); page.wait_for_timeout(200)
        page.screenshot(path=str(OUT / "2_extended_hybrid.png"), full_page=True)
        page.keyboard.press("Escape"); page.wait_for_timeout(200)
        check(page.inner_text("#last") == "no cancel sound set", f"confirm-only concept: {page.inner_text('#last')!r}")
        check(not errors, f"no script errors {errors or ''}")
        httpd.shutdown()

        print("4. password screen")
        httpd, url = serve(make_site(tmp, "protected", protected))
        page = browser.new_page(viewport={"width": 1200, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url); page.wait_for_selector("#gate:not([hidden])", timeout=10000)
        page.screenshot(path=str(OUT / "4_gate.png"))
        check(page.locator(".bench").is_hidden() and page.evaluate("() => Object.keys(sounds).length") == 0,
              "locked: content hidden, no sounds loaded")
        page.keyboard.press("Escape"); page.wait_for_timeout(200)
        check(page.inner_text("#last") == "none yet", "keys do nothing while locked")
        page.fill("#pw", "wrong"); page.click("#gate button"); page.wait_for_timeout(300)
        check(page.inner_text("#pw-err") == "Wrong password. Try again.", f"wrong password: {page.inner_text('#pw-err')!r}")
        page.fill("#pw", TEST_PW); page.click("#gate button")
        page.wait_for_function("() => !document.getElementById('loadmsg').textContent.startsWith('Loading')", timeout=20000)
        check(page.locator(".bench").is_visible() and page.inner_text("#loadmsg") == "", "right password opens the page and loads sounds")
        page.reload(); page.wait_for_timeout(800)
        check(page.locator("#gate").is_hidden() and page.locator(".bench").is_visible(), "stays open after a reload")
        check(not errors, f"no script errors {errors or ''}")
        httpd.shutdown()

        print("3. truncated sounds.json")
        httpd, url = serve(make_site(tmp, "truncated", truncated))
        page, errors = open_page(browser, url, "3_truncated.png")
        msg = page.inner_text("#loadmsg")
        check(page.locator("#loadmsg .err").count() == 1 and "line" in msg.lower() and "column" in msg.lower(),
              f"error with line and column: {msg!r}")
        check(page.locator("#notes").is_hidden(), "no empty design rules box when sounds.json is broken")
        httpd.shutdown()

        browser.close()

    print(f"\nScreenshots: {OUT}")
    print("ALL CHECKS PASSED" if not failures else f"{len(failures)} CHECK(S) FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
