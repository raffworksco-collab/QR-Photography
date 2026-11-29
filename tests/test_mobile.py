import os
from tempfile import TemporaryDirectory
import unittest

from test_lan import gallery
from test_operator import add


@unittest.skipUnless(os.getenv("QR_BROWSER_TEST"), "Windows Chrome integration")
class BrowserTests(unittest.TestCase):
    def test_operator_and_mobile_guest(self):
        from PIL import Image
        from io import BytesIO
        from threading import BoundedSemaphore
        from photo_ai import PhotoAI
        from setup_ai import MODEL
        from playwright.sync_api import sync_playwright
        with TemporaryDirectory() as folder, gallery(folder) as server, sync_playwright() as p:
            source = os.environ["QR_TEST_PORTRAIT"]
            with Image.open(source) as img:
                jpg = BytesIO()
                img.convert("RGB").save(jpg, "JPEG")
            add(server.photos, jpg.getvalue())
            server.ai = PhotoAI(server.photos, MODEL)
            server.selfie_slot = BoundedSemaphore(1)
            server.ai.index_one()
            browser = p.chromium.launch(channel="chrome",args=["--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream"])
            try:
                mobile = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
                mobile.goto(server.origin + "/?via=qr")
                mobile.locator("#camera").click()
                mobile.locator("#snap").click()
                mobile.locator("#self-preview").wait_for()
                mobile.locator("#cancel-selfie").click()
                self.assertIsNone(mobile.locator("#camera-view").evaluate("v => v.srcObject"))
                mobile.locator("#selfie").set_input_files(source)
                mobile.locator("#match").click()
                mobile.get_by_text("1 possible matches across 1 of 1 events.").wait_for(state="attached")
                self.assertTrue(mobile.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                mobile.locator("[data-preview]").first.click()
                with mobile.expect_download() as dl:
                    mobile.locator("#download-link").click()
                self.assertEqual(dl.value.suggested_filename, "UTHM-00001.jpg")

                admin = browser.new_page()
                admin.goto(server.origin + "/admin.html")
                admin.locator("#theme-toggle").click()
                from playwright.sync_api import expect
                expect(admin.locator("body")).to_have_attribute("data-theme","dark")
                admin.reload()
                expect(admin.locator("body")).to_have_attribute("data-theme","dark")
                admin.locator("#settings").click()
                admin.locator("#auto-publish").check()
                admin.get_by_text("Auto-publish enabled.").wait_for()
                admin.reload()
                admin.locator("#settings").click()
                expect(admin.locator("#auto-publish")).to_be_checked()
                admin.locator("#auto-publish").uncheck()
                admin.get_by_text("New imports will wait for review.",exact=True).wait_for()
                server.photos.set_hero("as-film")
                server.event_name = "Majlis Perkahwinan"
                mobile.reload()
                expect(mobile.get_by_role("heading",name="Majlis Perkahwinan")).to_be_visible()
                expect(mobile.get_by_role("img",name="AS Film Studio")).to_be_visible()
                assert mobile.get_by_role("img",name="AS Film Studio").evaluate("img => img.decode().then(() => img.naturalWidth)") > 0
                admin.locator("#tab-overview").click()
                admin.locator("#show-event-qr").click()
                expect(admin.locator("#qr-event-name")).to_have_text("Majlis Perkahwinan")
                expect(admin.get_by_text("Event Utama", exact=True)).to_have_count(0)
                with admin.expect_download() as qr_file:
                    admin.locator("#download-qr").click()
                import cv2
                import numpy as np
                image = cv2.imdecode(np.frombuffer(qr_file.value.path().read_bytes(), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
                self.assertEqual(qr_file.value.suggested_filename, "QR-Majlis Perkahwinan.png")
                self.assertGreater(image.shape[0], 1900)
                decoded = cv2.QRCodeDetector().detectAndDecode(cv2.resize(image,(600,600)))[0]
                self.assertEqual(decoded, server.origin+"/?via=qr")
                admin.get_by_role("button",name="Close",exact=True).click()
                self.assertFalse(admin.locator("#operator-qr").is_visible())
                admin.locator("#tab-review").click()
                expect(admin.locator("#review")).to_have_value("held")
                admin.locator("#review").select_option("")
                admin.locator("#manage-list input").check()
                admin.locator("[data-action=hold]").click()
                admin.locator("#manage-list").get_by_text("Awaiting review",exact=False).wait_for()
                admin.locator("#manage-list input").check()
                admin.route("**/api/manage",lambda route: route.abort())
                admin.locator("[data-action=publish]").click()
                admin.get_by_text("Publish unconfirmed.",exact=False).wait_for()
                self.assertTrue(admin.locator("#manage-list input").is_checked())
                admin.unroute("**/api/manage")
                admin.locator("[data-action=publish]").click()
                admin.get_by_text("1 of 1 photos published.",exact=False).wait_for()
                admin.locator("#manage-list").get_by_text("Published",exact=False).wait_for()
                admin.locator("#manage-list input").check()
                admin.get_by_text("Edit selected metadata").click()
                admin.locator("#edit-prefix").fill("TEST")
                admin.locator("[data-action=edit]").click()
                admin.locator("#decision [value=yes]").click()
                admin.locator("#manage-list").get_by_text("TEST-00001",exact=False).wait_for()
                admin.locator("#manage-list input").check()
                admin.locator("[data-action=delete]").click()
                admin.locator("#decision [value=yes]").click()
                admin.get_by_text("Page 1 · 0 photos").wait_for()
            finally:
                browser.close()
