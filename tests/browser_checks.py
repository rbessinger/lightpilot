"""Clicks every control in a real browser. Start LightPilot on port 8094 with a copy of
shows/wedding_demo.json in /tmp/bt/shows, then run: python3 tests/browser_checks.py (needs playwright)."""
import asyncio, json, urllib.request
from playwright.async_api import async_playwright
BASE = "http://127.0.0.1:8094"
st = lambda: json.loads(urllib.request.urlopen(BASE + "/state").read())
results = []
def check(name, ok, detail=""):
    results.append((name, ok)); print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""))

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome",
                                    args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        # ---------------- phone controller (iPhone-size, touch)
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True)
        pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE + "/"); await pg.wait_for_timeout(2500)
        check("controller loads without script errors", not errs, errs)
        check("4 cue buttons render", await pg.locator("[data-cue]").count() == 4)
        await pg.click("button.go"); await pg.wait_for_timeout(400)
        check("GO fires cue 1", st()["scene"] == "Grand entrance")
        await pg.click("[data-cue='Cake cutting']"); await pg.wait_for_timeout(400)
        check("tap cue fires it", st()["scene"] == "Cake cutting")
        await pg.click("text=RELEASE"); await pg.wait_for_timeout(400)
        check("RELEASE back to autopilot", st()["scene"] is None)
        await pg.click("[data-pos='Couple center']"); await pg.wait_for_timeout(400)
        check("position button", st()["position"] == "Couple center")
        # hold buttons: press and release
        for name in ("blinder", "strobe", "fog"):
            el = pg.locator(f"[data-hold='{name}']")
            box = await el.bounding_box()
            await pg.mouse.move(box["x"] + 10, box["y"] + 10); await pg.mouse.down(); await pg.wait_for_timeout(350)
            on = st()["ov"][name] if name != "fog" else st()["sfx"]["fog_hold"]
            await pg.mouse.up(); await pg.wait_for_timeout(350)
            off = st()["ov"][name] if name != "fog" else st()["sfx"]["fog_hold"]
            check(f"hold {name}: on while held, off when released", on and not off, (on, off))
        await pg.click("#bo"); await pg.wait_for_timeout(300)
        check("blackout toggles on", st()["ov"]["blackout"])
        await pg.click("#bo"); await pg.wait_for_timeout(300)
        check("blackout toggles off", not st()["ov"]["blackout"])
        check("sparks FIRE disabled until armed", await pg.locator("#fire3").is_disabled())
        await pg.click("#arm"); await pg.wait_for_timeout(500)
        check("ARM arms sparks + countdown shows", st()["sfx"]["sparks_armed"] and "ARMED" in await pg.inner_text("#arm"))
        check("FIRE enabled when armed", not await pg.locator("#fire3").is_disabled())
        await pg.click("#fire3"); await pg.wait_for_timeout(300)
        check("FIRE 3s fires", st()["sfx"]["sparks_firing"])
        await pg.click("text=STOP ALL EFFECTS"); await pg.wait_for_timeout(400)
        s = st()["sfx"]
        check("STOP ALL kills sparks and disarms", not s["sparks_firing"] and not s["sparks_armed"])
        await pg.click("#bub"); await pg.wait_for_timeout(300)
        check("bubbles toggle", st()["sfx"]["bubbles"])
        await pg.fill("#haze", "60"); await pg.dispatch_event("#haze", "input"); await pg.wait_for_timeout(300)
        check("haze slider", abs(st()["sfx"]["haze"] - 0.6) < 0.01)
        await pg.click("[data-style='rave']"); await pg.wait_for_timeout(300)
        check("vibe buttons", st()["style"] == "rave")
        await pg.click("[data-pal='ocean']"); await pg.wait_for_timeout(300)
        check("palette lock", st()["palette_lock"] == "ocean")
        await pg.click("[data-eff='chase']"); await pg.wait_for_timeout(300)
        check("effect lock", st()["effect_lock"] == "chase")
        await pg.click("text=UNLOCK"); await pg.wait_for_timeout(300)
        check("unlock", st()["palette_lock"] is None and st()["effect_lock"] is None)
        await pg.fill("#master", "40"); await pg.dispatch_event("#master", "input"); await pg.wait_for_timeout(300)
        check("master slider", abs(st()["ov"]["master"] - 0.4) < 0.01)
        await pg.click("#manual .sw >> nth=0"); await pg.wait_for_timeout(300)
        check("manual color turns autopilot off", not st()["ov"]["autopilot"])
        await pg.click("#ap"); await pg.wait_for_timeout(300)
        check("AUTO back on", st()["ov"]["autopilot"])
        await pg.fill("#master", "100"); await pg.dispatch_event("#master", "input")
        check("no script errors after all taps", not errs, errs)
        w = await pg.evaluate("document.documentElement.scrollWidth")
        check("no sideways scrolling on a phone", w <= 391, w)
        await pg.screenshot(path="/tmp/test_phone.png", full_page=True)

        # ---------------- Rig Studio on a laptop
        page = await b.new_page(viewport={"width": 1440, "height": 900}); errs2 = []
        page.on("pageerror", lambda e: errs2.append(str(e)))
        dialogs = []
        page.on("dialog", lambda d: (dialogs.append(d.message), asyncio.ensure_future(d.accept())))
        await page.goto(BASE + "/rig"); await page.wait_for_timeout(5000)
        check("Rig Studio loads, 3D renders", not errs2 and await page.locator("canvas").count() == 1, errs2)
        check("11 fixtures listed", await page.locator("#fxlist .fx").count() == 11)
        # add 2 hazers via library
        await page.click(".tabs >> text=Add"); await page.wait_for_timeout(500)
        await page.fill("#libq", "rgbw"); await page.wait_for_timeout(200)
        await page.click("#lib [data-path='generic_rgbw_8ch.json']")
        await page.fill("#addQty", "3"); await page.fill("#addName", "Wash")
        await page.select_option("#addPlace", "truss")
        await page.click("#addGo"); await page.wait_for_timeout(500)
        check("Add tab adds 3 fixtures", await page.locator("#fxlist .fx").count() == 14)
        await page.click("#apply"); await page.wait_for_timeout(1500)
        saved = json.load(open("/tmp/bt/shows/wedding_demo.json"))
        new = [f for f in saved["fixtures"] if f["name"].startswith("Wash")]
        addrs = sorted(f["address"] for f in new)
        check("Save & apply writes them to the show file", len(new) == 3, [f["name"] for f in saved["fixtures"]])
        check("auto-addressing picked free, non-overlapping channels", addrs == [49, 74, 82], addrs)
        check("new fixtures are live", all(f["name"] in st()["fixtures"] for f in new))
        # patch tab conflict detection
        await page.click(".tabs >> text=Patch"); await page.wait_for_timeout(400)
        check("patch map shows no conflict", "conflict" not in (await page.inner_text("#patchMsg")).lower())
        # make a conflict in the editor, try to save
        await page.click(".tabs >> text=Rig"); await page.click("#fxlist .fx >> nth=1"); await page.wait_for_timeout(300)
        await page.fill("#eAddr", "2"); await page.dispatch_event("#eAddr", "input")
        await page.click(".tabs >> text=Patch"); await page.wait_for_timeout(300)
        check("patch map flags the conflict in red", await page.locator(".patch .clash").count() > 0)
        await page.click("#apply"); await page.wait_for_timeout(800)
        check("saving a conflict is refused with a message", dialogs and "overlaps" in dialogs[-1], dialogs)
        check("show file untouched after refused save", json.load(open("/tmp/bt/shows/wedding_demo.json")) == saved)
        await page.reload(); await page.wait_for_timeout(4000)
        # program a cue from the UI
        await page.click(".tabs >> text=Rig"); await page.click("#fxlist .fx >> nth=0")
        await page.click(".tabs >> text=Program"); await page.wait_for_timeout(300)
        await page.click("#progSw [data-c='#00c8ff']"); await page.wait_for_timeout(300)
        check("programmer changes the light live", st()["fixtures"]["Tetra L2"][0] != "#000000" and "Tetra L2" in st()["programmer"])
        await page.fill("#sceneName", "Speeches"); await page.fill("#cueFade", "2")
        await page.select_option("#cueHaze", "0")
        await page.click("#sceneStore"); await page.wait_for_timeout(800)
        saved = json.load(open("/tmp/bt/shows/wedding_demo.json"))
        cue = [c for c in saved["scenes"] if c["name"] == "Speeches"]
        check("Store cue saves look + fade + effect", cue and cue[0]["looks"]["Tetra L2"]["color"] == "#00c8ff"
              and cue[0]["fade"] == 2 and cue[0]["sfx"] == {"haze": 0.0}, cue)
        # mover position from UI
        await page.click("#progNone"); await page.click(".tabs >> text=Rig")
        await page.click("#fxlist .fx:has-text('Mover L')"); await page.click(".tabs >> text=Program")
        await page.wait_for_timeout(300)
        check("pan/tilt sliders appear for a moving head", await page.locator("#ptBox").is_visible())
        await page.fill("#progPan", "200"); await page.dispatch_event("#progPan", "input"); await page.wait_for_timeout(400)
        check("pan slider moves the mover live", abs(st()["pan_tilt"]["Mover L"][0] - 0.2) < 0.02, st()["pan_tilt"])
        await page.fill("#posName", "DJ booth"); await page.click("#posStore"); await page.wait_for_timeout(600)
        check("Store position saves it", any(p["name"] == "DJ booth" for p in json.load(open("/tmp/bt/shows/wedding_demo.json"))["positions"]))
        await page.click("#progClear")
        await page.click("[data-up='4']"); await page.wait_for_timeout(800)
        order = [c["name"] for c in json.load(open("/tmp/bt/shows/wedding_demo.json"))["scenes"]]
        check("cue reorder (move Speeches up)", order.index("Speeches") == 3, order)
        # identify
        await page.click(".tabs >> text=Rig"); await page.click("#fxlist [data-id='Tetra R1']"); await page.wait_for_timeout(400)
        check("ID button flashes one fixture", st()["identify"] == "Tetra R1")
        await page.click("#fxlist [data-id='Tetra R1']"); await page.wait_for_timeout(400)
        check("ID toggles off", st()["identify"] is None)
        for cam in ("Front", "Top", "3D"):
            await page.click(f"[data-cam] >> text={cam}"); await page.wait_for_timeout(300)
        check("no script errors in Rig Studio", not errs2, errs2)
        await page.screenshot(path="/tmp/test_rig.png")
        # Rig Studio on a phone
        ph = await ctx.new_page(); errs3 = []; ph.on("pageerror", lambda e: errs3.append(str(e)))
        await ph.goto(BASE + "/rig"); await ph.wait_for_timeout(4000)
        check("Rig Studio works on a phone screen", not errs3 and await ph.locator("#fxlist .fx").count() == 14, errs3)
        await ph.screenshot(path="/tmp/test_rig_phone.png")
        await b.close()
    print(f"\n{sum(ok for _, ok in results)}/{len(results)} browser checks passed")
if __name__ == "__main__":
    asyncio.run(main())
