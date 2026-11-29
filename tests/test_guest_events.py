from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
import os
import unittest

from test_lan import gallery


@unittest.skipUnless(os.getenv("QR_BROWSER_TEST"), "Requires Chrome and the portrait fixture")
class GuestEvents(unittest.TestCase):
    def test_four_event_mobile_workflow(self):
        from playwright.sync_api import sync_playwright, expect
        from photo_ai import PhotoAI
        from setup_ai import MODEL
        with ExitStack() as stack:
            root = Path(stack.enter_context(TemporaryDirectory()))
            events = [stack.enter_context(gallery(root / str(i))) for i in range(4)]
            for i, server in enumerate(events):
                server.event_name = f"Hall {i+1}"
                server.ai = PhotoAI(server.photos, MODEL)
                server.selfie_slot = BoundedSemaphore(1)
            from desktop import EventDesk
            desk = EventDesk.__new__(EventDesk)
            desk.servers = {s.event_name:s for s in events}
            desk.events = {s.event_name:{"name":s.event_name} for s in events}
            for server in events:
                key = server.event_name
                server.set_group = lambda group, key=key: desk.events[key].update(group=group)
                server.group_names = lambda: list(desk.events)
                server.search_events = lambda key=key: desk.linked_events(key)
            browser = stack.enter_context(sync_playwright()).chromium.launch(channel="chrome")
            stack.callback(browser.close)
            guest = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            operator = browser.new_page()
            portrait = os.environ["QR_TEST_PORTRAIT"]
            for server in events:
                operator.goto(server.origin+"/admin.html")
                operator.locator("#settings").click()
                operator.locator("#banner-form[data-loaded=yes] select[name=group]").select_option("Hall 1")
                operator.get_by_role("button",name="Save settings").click()
                expect(operator.locator("#banner-form output")).to_have_text("Settings saved.")
                guest.goto(server.origin)
                guest.locator("#community summary").click()
                guest.locator("#guest-file").set_input_files(portrait)
                guest.get_by_role("button",name="Send for review").click()
                expect(guest.locator("#receipt")).to_contain_text("Sent for review")
                expect(guest.locator("#received-dialog")).to_be_visible()
                guest.get_by_text("Got it",exact=True).click()
                self.assertEqual(server.photos.search({})["total"],0)
                operator.locator("#tab-review").click()
                operator.locator("#reload").click()
                operator.locator("#manage-list input").check()
                operator.locator("[data-action=publish]").click()
                expect(operator.locator("#manage-message")).to_contain_text("photos published")
                self.assertTrue(server.ai.index_one())
            # The checkbox must affect a real operator import, even for a JPG without EXIF.
            operator.locator("#settings").click()
            operator.locator("#auto-publish").check()
            expect(operator.locator("#auto-publish-status")).to_contain_text("enabled")
            operator.locator("#zone-form input").fill("East Wing")
            operator.locator("#zone-form button").click()
            expect(operator.locator("#zone-note")).to_have_text("Zone saved.")
            operator.locator("#tab-upload").click()
            operator.locator("#zone").select_option(label="East Wing")
            operator.locator("#files").set_input_files(Path(__file__).with_name("fixture.jpg"))
            operator.locator("#upload").click()
            expect(operator.locator("#batch-list")).to_contain_text("Live")
            self.assertEqual(events[-1].photos.search({})["total"],2)
            guest.goto(events[0].origin)
            guest.locator("#selfie").set_input_files(portrait)
            guest.locator("#match").click()
            expect(guest.locator("#event-matches a")).to_have_count(4)
            for link in guest.locator("#event-matches a").all():
                self.assertEqual(guest.request.get(link.get_attribute("href")).status,200)
            del desk.servers[events[-1].event_name]
            guest.locator("#match").click()
            expect(guest.locator("#match-status")).to_contain_text("Offline: Hall 4")
            expect(guest.locator("#event-matches a")).to_have_count(3)
            guest.locator("#selfie").set_input_files(Path(__file__).resolve().parents[1]/"design-preview/gallery/two-faces.jpg")
            guest.locator("#match").click()
            expect(guest.locator("#match-status")).to_contain_text("More than one face")
            expect(guest.locator("#event-matches a")).to_have_count(0)


class ConcurrentGuests(unittest.TestCase):
    def test_parallel_uploads_and_duplicate_retries(self):
        from concurrent.futures import ThreadPoolExecutor
        from io import BytesIO
        from urllib.request import Request, urlopen
        import json
        from PIL import Image
        with TemporaryDirectory() as folder, gallery(folder) as host:
            host.photos.set_auto_publish(True)
            def submit(i):
                data=BytesIO()
                Image.new("RGB",(32,32),(20*i,15,40)).save(data,"JPEG")
                req=Request(host.origin+"/api/guest-upload",data=data.getvalue(),headers={"Content-Type":"image/jpeg","Origin":host.origin})
                with urlopen(req) as response:return json.load(response)["code"]
            with ThreadPoolExecutor(max_workers=6) as pool:
                codes=list(pool.map(submit,[0,1,2,3,4,5,0,1]))
            self.assertEqual(len(set(codes)),6)
            self.assertEqual(codes[:2],codes[-2:])
            self.assertEqual(host.photos.search({},operator=True)["total"],6)
            self.assertEqual(host.photos.search({})["total"],0)
