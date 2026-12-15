from playwright.sync_api import sync_playwright
B="https://davidportodiaz.com/recomendaciones/"
with sync_playwright() as p:
    br=p.chromium.launch(headless=True,args=["--disable-extensions"])
    try:
        pg=br.new_page(viewport={"width":1366,"height":900})
        pg.goto(B,wait_until="networkidle")
        print("t0",pg.inner_text("[data-catalogue-count]")[:60])
        pg.wait_for_timeout(6000)
        print("t6",pg.inner_text("[data-catalogue-count]")[:60])
        for q in ("a","el","terror"):
            pg.goto(B+"#q="+q,wait_until="networkidle");pg.wait_for_timeout(4000)
            print(q,pg.inner_text("[data-catalogue-count]")[:60],pg.locator("[data-catalogue-book]:visible").count())
        pg.goto(B+"#precio_min=5&precio_max=10",wait_until="networkidle");pg.wait_for_timeout(4000)
        print("precio",pg.inner_text("[data-catalogue-count]")[:60],pg.locator("[data-catalogue-book]:visible").count())
        pg.goto(B+"#genero=terror&precio_min=5000",wait_until="networkidle");pg.wait_for_timeout(4000)
        print("vacio",pg.inner_text("[data-catalogue-count]")[:60],pg.locator("[data-catalogue-empty]").is_visible())
        pg.goto(B+"#estado=proximos",wait_until="networkidle");pg.wait_for_timeout(4000)
        print("proximos",pg.inner_text("[data-catalogue-count]")[:60])
    finally:
        br.close()
