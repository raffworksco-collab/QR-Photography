from http.client import HTTPConnection
from tempfile import TemporaryDirectory
import json
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from PIL import Image
from contextlib import closing
import unittest
from test_lan import gallery, JPEG


def request(server, path, data, headers):
    conn = HTTPConnection("127.0.0.1",server.server_port,timeout=5)
    try:
        conn.request("POST",path,data,headers)
        result = conn.getresponse()
        return result.status,result.read()
    finally:
        conn.close()


class SenderTests(unittest.TestCase):
    def test_pair_retry_review_event_isolation(self):
        with TemporaryDirectory() as a, TemporaryDirectory() as b, gallery(a) as first, gallery(b) as second:
            def pair(server):
                headers = {"X-QR-Upload":"1","Origin":server.origin}
                path = "/api/photographer/pair"
                data = json.dumps({"prefix":"UTHM","session":"pagi","zone":"lobi"})
                self.assertEqual(request(server,path,data,{})[0],403)
                status,qr = request(server,path,data,headers)
                self.assertEqual(status,200)
                self.assertIn(b"<svg",qr)
                with closing(server.photos.connect()) as db:
                    return db.execute("SELECT event,token FROM photographer").fetchone()
            event,token = pair(first)
            self.assertEqual(pair(first),(event,token))
            second_event,second_token = pair(second)
            headers = {"X-QR-Event":event,"Authorization":"Bearer "+token,"Content-Type":"image/jpeg"}
            path = "/api/photographer/upload"
            self.assertEqual(request(second,path,JPEG,headers)[0],403)
            self.assertEqual(request(first,path,JPEG,{})[0],403)
            self.assertEqual(request(first,path,b"unreadable",headers)[0],400)
            for status in (201,200):
                got,data=request(first,path,JPEG,headers)
                self.assertEqual(got,status,data)
                self.assertEqual(json.loads(data),{"code":"UTHM-00001","event":event,"duplicate":status==200})
            self.assertEqual(first.photos.search({})["total"],0)
            self.assertEqual(first.photos.search({},operator=True)["total"],1)

            def upload(server, event, token, name, color):
                image = BytesIO()
                Image.new("RGB",(20,20),color).save(image,"JPEG")
                headers = {"X-QR-Event":event,"Authorization":"Bearer "+token,
                           "X-QR-Photographer":name,"Content-Type":"image/jpeg"}
                for _ in range(30):
                    status, body = request(server,path,image.getvalue(),headers)
                    if status != 429:
                        self.assertEqual(status,201,body)
                        return json.loads(body)["code"]
                    time.sleep(.03)
                self.fail("Upload stayed busy")

            with ThreadPoolExecutor(max_workers=3) as workers:
                uploads = [workers.submit(upload,*args) for args in (
                    (first,event,token,"Ana","red"), (first,event,token,"Badrul","blue"),
                    (second,second_event,second_token,"Chong","green"))]
                codes = [future.result() for future in uploads]
            self.assertEqual(len(set(codes[:2])),2)
            self.assertEqual(codes[2],"UTHM-00001")
            self.assertEqual(first.photos.search({},operator=True)["photographers"],["Ana","Badrul"])
            result = second.photos.search({"photographer":"Chong"},operator=True)
            self.assertEqual(result["total"],1)
            self.assertEqual(result["photos"][0]["photographer"],"Chong")
