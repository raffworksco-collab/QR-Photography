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
            expect(page.locator("#connection-status")).to_contain_text("Local Wi-Fi")
            page.locator("#tab-connection").click()
            page.get_by_text("Quick start", exact=True).click()
            expect(page.locator("#setup-ai-status")).to_contain_text("Setup-AI.bat")
            server.ai = object()
            page.locator("#check-connection").click()
            expect(page.locator("#setup-ai-status")).to_contain_text("On-device AI ready")

            page.locator("#tab-overview").click()
            page.locator("#show-event-qr").click()
            expect(page.locator("#qr-event-name")).to_have_text(server.event_name)
            expect(page.get_by_text("Event Utama", exact=True)).to_have_count(0)
            expect(page.locator("#qr-display")).to_have_attribute("src", "./lan-qr.svg")
            with page.expect_download() as download:
                page.locator("#download-qr").click()
            self.assertEqual(download.value.suggested_filename, "QR-Event UTHM.png")
            png = np.frombuffer(Path(download.value.path()).read_bytes(), dtype=np.uint8)
            image = cv2.imdecode(png, cv2.IMREAD_GRAYSCALE)
            decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.resize(image, (420, 420), interpolation=cv2.INTER_NEAREST))
            self.assertEqual(decoded, server.origin + "/?via=qr")
            page.locator("#operator-qr").get_by_role("button", name="Close").click()
            page.locator("#tab-connection").click()

            server.public_url = server.origin + "/e/event-uthm/"
            server.event_qr = qr_svg(server.public_url)
            server.gateway_state = "online"
            page.locator("#check-connection").click()
            expect(page.locator("#public-preview")).to_have_attribute("href", server.public_url)
            expect(page.locator("#public-preview")).to_be_visible()
            server.gateway_state = "reconnecting"
            page.locator("#check-connection").click()
            expect(page.locator("#connection-status")).to_contain_text("Gateway reconnecting")
            expect(page.locator("#public-preview")).to_be_hidden()
            page.locator("#tab-overview").click()
            page.locator("#show-event-qr").click()
            expect(page.locator("#qr-lan-link")).to_have_attribute("href", server.origin + "/")
            expect(page.locator("#qr-lan-link")).to_be_visible()
            page.locator("#operator-qr").get_by_role("button", name="Close").click()
            page.locator("#tab-connection").click()

            def reject_status(route):
                route.abort()

            page.route("**/api/operator/workspace", reject_status)
            page.locator("#check-connection").click()
            expect(page.locator("#connection-status")).to_contain_text("Host unreachable")
            page.unroute("**/api/operator/workspace", reject_status)
            page.locator("#check-connection").click()
            expect(page.locator("#connection-status")).to_contain_text("Host online")

            page.locator("#tab-upload").click()
            page.get_by_label("Import folder").check()
            page.locator("#folder").set_input_files(folder)
            page.locator("#fallback").fill("2026-11-29T10:00")
            failed_requests = []

            def disconnect(route):
                failed_requests.append(route.request.url)
                route.abort()

            page.route("**/api/import", disconnect)
            page.locator("#upload").click()
            expect(page.locator("#batch-message")).to_contain_text("Batch paused", timeout=12000)
            expect(page.locator("#batch-status")).to_contain_text("1 failed")
            expect(page.locator("#batch-status")).to_contain_text("2 waiting")
            self.assertEqual(len(failed_requests), 3)
            page.unroute("**/api/import", disconnect)
            page.locator("#retry").click()
            expect(page.locator("#batch-status")).to_contain_text("1 held")
            expect(page.locator("#batch-status")).to_contain_text("0 failed")

            def pause_while_uploading(route):
                page.locator("#pause-batch").click()
                route.continue_()

            page.route("**/api/import", pause_while_uploading, times=1)
            page.locator("#resume-batch").click()
            expect(page.locator("#batch-message")).to_contain_text("Batch paused")
            expect(page.locator("#batch-status")).to_contain_text("1 waiting")
            page.locator("#resume-batch").click()
            expect(page.locator("#batch-status")).to_contain_text("3/3 processed")
            expect(page.locator("#batch-status")).to_contain_text("3 held")
            self.assertEqual(server.photos.search({}, operator=True)["total"], 3)
            self.assertEqual(errors, [])
            browser.close()
