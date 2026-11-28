import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from start_local import qr_svg
from test_lan import gallery


@unittest.skipUnless(os.getenv("QR_BROWSER_TEST"), "Windows browser integration")
class LocalOperatorChanges(unittest.TestCase):
    def test_event_qr_status_and_batch_recovery(self):
        import cv2
        import numpy as np
        from PIL import Image
        from playwright.sync_api import expect, sync_playwright

        with TemporaryDirectory() as temp, gallery(Path(temp) / "event") as server, sync_playwright() as playwright:
            folder = Path(temp) / "batch"
            nested = folder / "sub"
            nested.mkdir(parents=True)
            for name, color in (("first", "red"), ("second", "blue"), ("third", "green")):
                Image.new("RGB", (32, 32), color).save(nested / f"{name}.jpg")

            server.event_name = "Event UTHM"
            browser = playwright.chromium.launch(channel=os.getenv("QR_BROWSER_CHANNEL", "chrome"))
            page = browser.new_page(accept_downloads=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(server.origin + "/admin.html")
            expect(page.locator("#connection-status")).to_contain_text("Mod Wi-Fi setempat")
            page.get_by_text("Panduan mula", exact=True).click()
            expect(page.locator("#setup-ai-status")).to_contain_text("Setup-AI.bat")
            server.ai = object()
            page.locator("#check-connection").click()
            expect(page.locator("#setup-ai-status")).to_contain_text("AI lokal aktif")

            page.locator("#show-event-qr").click()
            expect(page.locator("#qr-event-name")).to_have_text(server.event_name)
            expect(page.get_by_text("Event Utama", exact=True)).to_have_count(0)
            expect(page.locator("#qr-display")).to_have_attribute("src", "./event-qr.svg")
            with page.expect_download() as download:
                page.locator("#download-qr").click()
            self.assertEqual(download.value.suggested_filename, "QR-Event UTHM.png")
            png = np.frombuffer(Path(download.value.path()).read_bytes(), dtype=np.uint8)
            image = cv2.imdecode(png, cv2.IMREAD_GRAYSCALE)
            decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.resize(image, (420, 420), interpolation=cv2.INTER_NEAREST))
            self.assertEqual(decoded, server.origin + "/?via=qr")
            page.locator("#operator-qr").get_by_role("button", name="Tutup").click()

            server.public_url = server.origin + "/e/event-uthm/"
            server.event_qr = qr_svg(server.public_url)
            server.gateway_state = "online"
            page.locator("#check-connection").click()
            expect(page.locator("#public-preview")).to_have_attribute("href", server.public_url)
            expect(page.locator("#public-preview")).to_be_visible()
            server.gateway_state = "reconnecting"
            page.locator("#check-connection").click()
            expect(page.locator("#connection-status")).to_contain_text("Gateway terputus")
            expect(page.locator("#public-preview")).to_be_hidden()
            page.locator("#show-event-qr").click()
            expect(page.locator("#qr-lan-link")).to_have_attribute("href", server.origin + "/")
            expect(page.locator("#qr-lan-link")).to_be_visible()
            page.locator("#operator-qr").get_by_role("button", name="Tutup").click()

            def reject_status(route):
                route.abort()

            page.route("**/api/operator/workspace", reject_status)
            page.locator("#check-connection").click()
            expect(page.locator("#connection-status")).to_contain_text("Server laptop tidak dapat dicapai")
            page.unroute("**/api/operator/workspace", reject_status)
            page.locator("#check-connection").click()
            expect(page.locator("#connection-status")).to_contain_text("Server laptop aktif")

            page.get_by_label("Bulk dari folder").check()
            page.locator("#folder").set_input_files(folder)
            page.locator("#fallback").fill("2026-11-29T10:00")
            failed_requests = []

            def disconnect(route):
                failed_requests.append(route.request.url)
                route.abort()

            page.route("**/api/import", disconnect)
            page.locator("#upload").click()
            expect(page.locator("#batch-message")).to_contain_text("Batch dijeda", timeout=12000)
            expect(page.locator("#batch-status")).to_contain_text("1 gagal")
            expect(page.locator("#batch-status")).to_contain_text("2 menunggu")
            self.assertEqual(len(failed_requests), 3)
            page.unroute("**/api/import", disconnect)
            page.locator("#retry").click()
            expect(page.locator("#batch-status")).to_contain_text("1 ditahan")
            expect(page.locator("#batch-status")).to_contain_text("0 gagal")

            def pause_while_uploading(route):
                page.locator("#pause-batch").click()
                route.continue_()

            page.route("**/api/import", pause_while_uploading, times=1)
            page.locator("#resume-batch").click()
            expect(page.locator("#batch-message")).to_contain_text("Batch dijeda")
            expect(page.locator("#batch-status")).to_contain_text("1 menunggu")
            page.locator("#resume-batch").click()
            expect(page.locator("#batch-status")).to_contain_text("3/3 diproses")
            expect(page.locator("#batch-status")).to_contain_text("3 ditahan")
            self.assertEqual(server.photos.search({}, operator=True)["total"], 3)
            self.assertEqual(errors, [])
            browser.close()
