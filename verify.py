#!/usr/bin/env python3
"""장기요양·복지 기준 빠른 계산기 — 390x844 검증 (Playwright)"""
import json, os, re, socket, threading, functools, http.server, sys
from playwright.sync_api import sync_playwright

ROOT = "/workspace/work/ltc-calc"
OUT = "/workspace/downloads/ltc-calc-verify"
os.makedirs(OUT, exist_ok=True)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

PORT = free_port()
Handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
class Quiet(Handler.func):
    def log_message(self, *a): pass
httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{PORT}/"

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  — " + str(detail)) if detail else ""))

def num(txt):
    return int(re.sub(r"[^0-9]", "", txt or "0") or 0)

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chromium", args=["--lang=ko-KR"])
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              is_mobile=True, has_touch=True, locale="ko-KR",
                              user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    page = ctx.new_page()
    console_errors, page_errors, failed = [], [], []
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: page_errors.append(str(e)))
    page.on("requestfailed", lambda r: failed.append(f"{r.url} :: {r.failure}"))

    resp = page.goto(BASE, wait_until="load")
    page.wait_for_timeout(600)
    check("index.html 200", resp and resp.status == 200, resp.status if resp else None)
    check("viewport 390x844", page.viewport_size == {"width": 390, "height": 844}, page.viewport_size)

    # ---------- horizontal overflow ----------
    def overflow():
        return page.evaluate("""() => {
            const de = document.documentElement;
            const wide = [...document.querySelectorAll('body *')]
              .filter(el => el.getBoundingClientRect().right > de.clientWidth + 1)
              .map(el => (el.tagName + '.' + (el.className||'')).slice(0,60));
            return {scrollWidth: de.scrollWidth, clientWidth: de.clientWidth, bodyScroll: document.body.scrollWidth, wide: wide.slice(0,6)};
        }""")
    ov = overflow()
    check("탭1 가로 넘침 없음", ov["scrollWidth"] <= ov["clientWidth"] and not ov["wide"], ov)

    def clipped():
        return page.evaluate("""() => [...document.querySelectorAll('.trow .c1, .jrow .jk')]
            .filter(el => el.scrollWidth > el.clientWidth + 1)
            .map(el => el.textContent.trim().slice(0,40))""")

    # ---------- defaults ----------
    check("기본 등급 1등급 선택", page.get_attribute('[data-grade="g1"]', "aria-pressed") == "true")
    limit_txt = page.inner_text("#limitText")
    check("1등급 월 한도 2,512,900원", num(limit_txt) == 2512900, limit_txt)
    res0 = page.inner_text("#result")
    check("기본 상태 본인부담 0원", "0원" in res0 and "2,512,900원" in res0)

    def copay():
        return num(page.inner_text(".rrow.key .v"))
    def share():
        txt = page.inner_text("#result")
        m = re.search(r"공단부담.*?([\d,]+원)", txt, re.S)
        return num(m.group(1)) if m else -1
    def over():
        txt = page.inner_text("#result")
        m = re.search(r"한도 초과.*?([\d,]+원)", txt, re.S)
        return num(m.group(1)) if m else -1
    def remain():
        txt = page.inner_text("#result")
        m = re.search(r"잔여 한도.*?([\d,]+원)", txt, re.S)
        return num(m.group(1)) if m else -1

    # ---------- 한도 100% 채우기 ----------
    page.click("#fillBtn"); page.wait_for_timeout(150)
    amt = num(page.input_value("#amount"))
    check("한도 채우기 → 입력 2,512,900", amt == 2512900, amt)
    check("일반 15% 본인부담 376,935원", copay() == 376935, copay())
    check("공단부담 2,135,965원", share() == 2135965, share())
    check("잔여 한도 0원", remain() == 0, remain())
    check("초과 0원", over() == 0, over())

    # ---------- 감경률 ----------
    for key, expect in (("r40", 226161), ("r60", 150774), ("med", 0)):
        page.click(f'[data-type="{key}"]'); page.wait_for_timeout(120)
        check(f"{key} 본인부담 {expect:,}원", copay() == expect, copay())
        if key == "med":
            check("의료급여 공단부담 = 전액", share() == 2512900, share())
    page.click('[data-type="std"]'); page.wait_for_timeout(100)

    # ---------- 등급별 한도 & 요약표 ----------
    for key, label, lim in (("g2", "2등급", 2331200), ("g3", "3등급", 1528200),
                            ("g4", "4등급", 1409700), ("g5", "5등급", 1208900),
                            ("cog", "인지지원등급", 676320), ("g1", "1등급", 2512900)):
        page.click(f'[data-grade="{key}"]'); page.wait_for_timeout(140)
        got = num(page.inner_text("#limitText"))
        check(f"{label} 한도 {lim:,}원", got == lim, got)
        check(f"{label} 결과카드 한도 일치", f"{lim:,}원" in page.inner_text("#result"))
        tag = page.inner_text("#gradeTag")
        check(f"{label} 요약표 등급 반영", label in tag, tag)
        # 금액은 한도로 클램프되어 있음
        check(f"{label} 금액 한도 내 클램프", num(page.input_value("#amount")) <= lim, page.input_value("#amount"))
        check(f"{label} 슬라이더 max", page.get_attribute("#slider", "max") == str(lim), page.get_attribute("#slider", "max"))

    # 요약표 값 확인 (1등급)
    tbl = page.inner_text("#summary")
    check("요약표 주야간보호 8~10시간 69,730", "69,730" in tbl)
    check("요약표 방문요양 60분 25,320", "25,320" in tbl)
    check("요약표 방문목욕 차량내 88,990", "88,990" in tbl)
    check("요약표 가족요양비 240,450", "240,450" in tbl)
    check("요약표 복지용구 1,600,000", "1,600,000" in tbl)
    check("요약표 글자 잘림 없음", len(clipped()) == 0, clipped())

    # ---------- 직접 입력(한도 초과) ----------
    page.click('[data-grade="g4"]'); page.wait_for_timeout(120)
    page.fill("#amount", "")
    page.type("#amount", "2000000", delay=8)
    page.wait_for_timeout(150)
    check("직접 입력 2,000,000 유지(콤마 포맷)", num(page.input_value("#amount")) == 2000000, page.input_value("#amount"))
    check("직접 입력 4등급 15% 본인부담 211,455", copay() == 211455, copay())
    check("한도 초과 590,300원", over() == 590300, over())
    check("잔여 한도 0", remain() == 0, remain())
    verdict = page.inner_text("#result")
    check("납부 예상 801,755원 표시", "801,755" in verdict, re.findall(r"납부 예상[^0-9]*([\d,]+원)", verdict))
    check("초과 경고 스타일", "exceed" in (page.get_attribute("#result", "class") or ""), page.get_attribute("#result", "class"))
    ov = overflow()
    check("초과 상태 가로 넘침 없음", ov["scrollWidth"] <= ov["clientWidth"] and not ov["wide"], ov)

    # ---------- 슬라이더 ----------
    page.eval_on_selector("#slider", "el => { el.value = '700000'; el.dispatchEvent(new Event('input',{bubbles:true})); }")
    page.wait_for_timeout(150)
    check("슬라이더 → 입력금액 동기화", num(page.input_value("#amount")) == 700000, page.input_value("#amount"))
    check("슬라이더 700,000 본인부담 105,000", copay() == 105000, copay())
    check("슬라이더 잔여 709,700", remain() == 709700, remain())

    # ---------- 초기화 ----------
    page.click("#clearBtn"); page.wait_for_timeout(120)
    check("초기화 입력 비움", page.input_value("#amount") == "", repr(page.input_value("#amount")))
    check("초기화 본인부담 0", copay() == 0, copay())

    # ---------- 스크린샷 (탭1) ----------
    page.click('[data-grade="g1"]'); page.wait_for_timeout(120)
    page.click('[data-type="std"]'); page.wait_for_timeout(120)
    page.fill("#amount", ""); page.type("#amount", "1800000", delay=5); page.wait_for_timeout(200)
    page.screenshot(path=f"{OUT}/ltc_tab_top.png")
    page.evaluate("document.querySelector('.tabbar').style.display='none'")
    page.wait_for_timeout(120)
    page.screenshot(path=f"{OUT}/ltc_tab.png", full_page=True)
    page.evaluate("document.querySelector('.tabbar').style.display=''")
    check("ltc_tab.png 저장", os.path.exists(f"{OUT}/ltc_tab.png"))

    # ---------- 탭2 ----------
    page.click("#tab-welfare"); page.wait_for_timeout(300)
    check("탭2 활성", page.get_attribute("#tab-welfare", "aria-selected") == "true")
    check("탭1 숨김", "on" not in (page.get_attribute("#panel-ltc", "class") or ""))
    check("중위소득 1인 2,564,238", num(page.inner_text("#median")) == 2564238, page.inner_text("#median"))
    crit = page.inner_text("#criteria")
    for v in ("820,556", "1,025,695", "1,230,834", "1,282,119"):
        check(f"1인 기준 {v} 표시", v in crit)
    ov = overflow()
    check("탭2 가로 넘침 없음", ov["scrollWidth"] <= ov["clientWidth"] and not ov["wide"], ov)

    official = {
        1: (2564238, [820556, 1025695, 1230834, 1282119]),
        2: (4199292, [1343773, 1679717, 2015660, 2099646]),
        3: (5359036, [1714892, 2143614, 2572337, 2679518]),
        4: (6494738, [2078316, 2597895, 3117474, 3247369]),
        5: (7556719, [2418150, 3022688, 3627225, 3778360]),
        6: (8555952, [2737905, 3422381, 4106857, 4277976]),
    }
    for h in range(1, 7):
        page.click(f'[data-house="{h}"]'); page.wait_for_timeout(140)
        med, vals = official[h]
        check(f"{h}인 중위소득 {med:,}", num(page.inner_text("#median")) == med, page.inner_text("#median"))
        got = [num(x) for x in re.findall(r"([\d,]{5,})원", page.inner_text("#criteria"))]
        check(f"{h}인 급여별 기준 4개 일치", got == vals, got)

    # 7인 이상
    page.click('[data-house="7"]'); page.wait_for_timeout(140)
    check("7인 중위소득 9,515,150", num(re.findall(r"[\d,]{5,}", page.inner_text("#median"))[0]) == 9515150, page.inner_text("#median"))
    check("7인 계산값 표시", "3,044,848" in page.inner_text("#criteria"), page.inner_text("#criteria"))

    # ---------- 소득인정액 판별 ----------
    page.click('[data-house="1"]'); page.wait_for_timeout(120)
    page.fill("#income", ""); page.type("#income", "800000", delay=5); page.wait_for_timeout(200)
    v = page.inner_text("#verdict")
    check("1인 800,000 → 생계 포함 4개 해당", "생계급여 기준 이하입니다" in v and "생계 · 의료 · 주거 · 교육급여 모두 신청 대상입니다" in v.replace("\n"," "), v)
    check("1인 800,000 판별 verdict ok 클래스", "ok" in (page.get_attribute("#verdict", "class") or ""))

    page.fill("#income", ""); page.type("#income", "1100000", delay=5); page.wait_for_timeout(200)
    v = page.inner_text("#verdict")
    check("1인 1,100,000 → 주거·교육만 해당", "주거급여 기준 이하입니다" in v and "주거급여 · 교육급여 신청 대상입니다" in v.replace("\n"," "), v)
    check("1인 1,100,000 의료 기준 초과 안내", "의료급여 기준(1,025,695원)보다 74,305원 많습니다" in v.replace("\n"," "), v)
    check("판별 목록에 음수 없음", "-" not in page.inner_text("#judge"), page.inner_text("#judge"))

    page.fill("#income", ""); page.type("#income", "2000000", delay=5); page.wait_for_timeout(200)
    v = page.inner_text("#verdict")
    check("1인 2,000,000 → 전체 기준 초과", "모든 급여 선정기준을 넘습니다" in v, v)
    check("초과 verdict none 클래스", "none" in (page.get_attribute("#verdict", "class") or ""))

    page.click('[data-house="4"]'); page.wait_for_timeout(120)
    page.fill("#income", ""); page.type("#income", "2078316", delay=5); page.wait_for_timeout(200)
    v = page.inner_text("#verdict")
    check("4인 2,078,316(생계 기준 동일) → 4개 해당", "모두 신청 대상" in v and "정확히 같습니다" in v, v)
    check("기준과 같음 표기", "기준과 같음" in page.inner_text("#judge"), page.inner_text("#judge"))

    # 스크린샷 (탭2)
    page.fill("#income", ""); page.type("#income", "1500000", delay=5); page.wait_for_timeout(250)
    page.screenshot(path=f"{OUT}/welfare_tab_top.png")
    page.evaluate("document.querySelector('.tabbar').style.display='none'")
    page.wait_for_timeout(120)
    page.screenshot(path=f"{OUT}/welfare_tab.png", full_page=True)
    page.evaluate("document.querySelector('.tabbar').style.display=''")
    check("welfare_tab.png 저장", os.path.exists(f"{OUT}/welfare_tab.png"))

    # ---------- PWA 자산 ----------
    man = page.evaluate("""async () => { const r = await fetch('./manifest.json'); const j = await r.json(); return {status:r.status, name:j.name, start:j.start_url, icons:j.icons.length}; }""")
    check("manifest 로드", man["status"] == 200 and man["icons"] == 3, man)
    for asset in ("sw.js", "icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png"):
        r = page.request.get(BASE + asset)
        check(f"{asset} 200", r.status == 200, r.status)
    sw = page.evaluate("""async () => { if (!('serviceWorker' in navigator)) return 'unsupported';
        const reg = await navigator.serviceWorker.getRegistration(); return reg ? (reg.active ? 'active' : 'registering') : 'none'; }""")
    page.wait_for_timeout(1200)
    check("서비스워커 등록", sw in ("active", "registering"), sw)

    # ---------- 콘솔 ----------
    check("콘솔 오류 0건", len(console_errors) == 0, console_errors[:5])
    check("페이지 예외 0건", len(page_errors) == 0, page_errors[:5])
    check("실패 요청 0건", len(failed) == 0, failed[:5])

    # ---------- 오프라인(PWA 캐시) ----------
    page.reload(wait_until="load"); page.wait_for_timeout(900)
    ctx.set_offline(True)
    try:
        page.reload(wait_until="domcontentloaded"); page.wait_for_timeout(600)
        lim = page.inner_text("#limitText")
        check("오프라인에서도 앱 로드", num(lim) == 2512900, lim)
        page.click("#fillBtn"); page.wait_for_timeout(150)
        check("오프라인 계산 동작", num(page.input_value("#amount")) == 2512900, page.input_value("#amount"))
    finally:
        ctx.set_offline(False)

    ctx.close(); browser.close()

httpd.shutdown()

passed = sum(1 for _, ok, _ in results if ok)
print(f"\n=== {passed}/{len(results)} PASS ===")
fails = [r for r in results if not r[1]]
for name, _, d in fails:
    print("FAILED:", name, "—", d)
json.dump([{"name": n, "ok": o, "detail": str(d)} for n, o, d in results],
          open("/workspace/work/ltc-calc/verify_results.json", "w"), ensure_ascii=False, indent=1)
sys.exit(0 if not fails else 1)
