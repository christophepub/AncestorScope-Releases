from pathlib import Path
from playwright.sync_api import sync_playwright, expect

racine = Path.cwd()
url = (racine / ".recette/AncestorScope-local.html").as_uri()
source = (racine / "exemple-fictif.ged").read_bytes()
exchange = source.replace("François /Exemple/".encode(), "Nestor /TemoinHorsLigne/" .encode())
assert exchange != source

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    print("Chromium", browser.version)
    for locale, ouvrir, demo in (
        ("fr-FR", "Ouvrir mon GEDCOM", "Essayer avec un arbre fictif"),
        ("en-US", "Open my GEDCOM", "Try a fictional tree"),
    ):
        context = browser.new_context(locale=locale, offline=True, accept_downloads=True)
        page = context.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        context.on("request", lambda r: requests.append((r.method, r.url)))
        page.goto(url)
        button = page.get_by_role("button", name=ouvrir)
        expect(button).to_be_enabled(timeout=40000)
        with page.expect_file_chooser() as picker:
            button.click()
        picker.value.set_files({"name": "arbre-fictif.ged", "mimeType": "text/plain", "buffer": exchange})
        page.locator("#recherche").fill("TemoinHorsLigne")
        page.get_by_role("button", name="Nestor TemoinHorsLigne", exact=False).click()
        disque = page.frame_locator("#vue").frame_locator("#disque")
        expect(disque.locator("canvas#c")).to_be_visible(timeout=30000)
        expect(page.locator("#enregistrer")).to_be_visible()
        with page.expect_download() as downloaded:
            page.locator("#enregistrer").click()
        assert "TemoinHorsLigne" in Path(downloaded.value.path()).read_text(encoding="utf-8")
        invalid = b"0 HEAD\r1 CHAR UTF-8\r0 @I1@ INDI\r1 NAME Fictif\xff\r0 TRLR\r"
        page.locator("#fichier").set_input_files({"name": "invalide-fictif.ged", "mimeType": "text/plain", "buffer": invalid})
        expect(page.locator("#etat")).to_contain_text("ligne 4" if locale == "fr-FR" else "line 4")
        expect(page.get_by_role("button", name=demo)).to_be_enabled()
        page.get_by_role("button", name=demo).click()
        expect(page.locator("#enregistrer")).to_be_visible(timeout=30000)
        with page.expect_download() as downloaded:
            page.locator("#enregistrer").click()
        html = Path(downloaded.value.path()).read_text(encoding="utf-8")
        assert "TemoinHorsLigne" not in html and "François Exemple" in html
        assert not errors, errors
        assert all(not u.startswith(("http://", "https://")) for _, u in requests), requests
        print(locale, "GEDCOM, démo, export HTML, aucune requête réseau")
        context.close()
