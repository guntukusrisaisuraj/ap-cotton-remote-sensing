import sys, tempfile, unittest
import threading, json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import numpy.ma as ma
import rasterio
from rasterio.transform import from_origin
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import phase4_acquisition as acq


class Response:
    def __init__(self, status=206, headers=None, body=b'II*\x00' + b'x' * 16380):
        self.status_code = status
        self.headers = headers or {'Content-Range': 'bytes 0-16383/500000', 'Accept-Ranges': 'bytes'}
        self.body, self.closed = body, False
    def iter_content(self, n): yield self.body
    def close(self): self.closed = True


class Session:
    def __init__(self, response): self.response, self.calls = response, []
    def get(self, url, **kw): self.calls.append((url, kw)); return self.response

class ChunkResponse(Response):
    def __init__(self, body, start=0, total=None, status=206, content_range=None):
        super().__init__(status=status, headers={'Content-Range': content_range or f'bytes {start}-{start+len(body)-1}/{total or start+len(body)}', 'Content-Length': str(len(body))}, body=body)
    def iter_content(self, chunk_size=None):
        n=chunk_size or 1
        for i in range(0, len(self.body), n): yield self.body[i:i+n]

class SequenceSession:
    def __init__(self, responses): self.responses=list(responses); self.calls=[]
    def get(self, url, **kw): self.calls.append((url,kw)); return self.responses.pop(0)


def fixture_data():
    info = {'width': 64, 'height': 64, 'crs': 'EPSG:32643', 'resolution': [20, 20], 'nodata': -9999}
    arr = ma.array(np.ones((64, 64), dtype='uint16'), mask=np.zeros((64, 64), dtype=bool))
    qc = {'height': 64, 'width': 64, 'crs': 'EPSG:32643', 'transform': [20, 0, 500000, 0, -20, 1700000], 'resolution': [20, 20], 'nodata': -9999, 'valid_pixels': 4096, 'nodata_pixels': 0, 'nodata_percent': 0}
    manifest = {'scenes': [{'id': 'scene1', 'datetime': '2024-06-01', 'window': {'col_off': 0, 'row_off': 0}, 'assets': {'B04': 'https://x/a.tif'}}]}
    return info, arr, qc, manifest


class Phase4AcquisitionTests(unittest.TestCase):
    def test_accounted_transport_exact_boundary_and_https(self):
        for size, should_pass in [(9, True), (10, True), (11, False)]:
            with self.subTest(size=size), tempfile.TemporaryDirectory() as td:
                ledger=acq.ByteLedger(Path(td)/'ledger.json',10)
                sess=SequenceSession([ChunkResponse(b'x'*size,total=size)])
                result=acq.accounted_range('https://public/item',0,size-1,ledger,sess)
                if should_pass:
                    self.assertEqual(b''.join(result),b'x'*size); self.assertEqual(ledger.accepted,size)
                else:
                    with self.assertRaisesRegex(acq.AcquisitionError,'exceeds remaining byte budget'): b''.join(result)
                    self.assertEqual(ledger.accepted,0)
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(acq.AcquisitionError,'HTTPS'):
                list(acq.accounted_range('http://public/item',0,0,acq.ByteLedger(Path(td)/'l',10),SequenceSession([])))

    def test_transport_rejects_200_and_bad_range_and_counts_retry(self):
        with tempfile.TemporaryDirectory() as td:
            ledger=acq.ByteLedger(Path(td)/'ledger.json',100)
            with self.assertRaisesRegex(acq.AcquisitionError,'HTTP 206'):
                list(acq.accounted_range('https://host/a',0,3,ledger,SequenceSession([ChunkResponse(b'abcd',total=4,status=200)])))
            with self.assertRaisesRegex(acq.AcquisitionError,'Content-Range'):
                list(acq.accounted_range('https://host/a',0,3,ledger,SequenceSession([ChunkResponse(b'abcd',total=4,content_range='bytes 1-4/8')])))
            sess=SequenceSession([ChunkResponse(b'abcd',total=4),ChunkResponse(b'abcd',total=4)])
            self.assertEqual(b''.join(acq.accounted_range('https://host/a',0,3,ledger,sess,request_id='retry-1')),b'abcd')
            self.assertEqual(b''.join(acq.accounted_range('https://host/a',0,3,ledger,sess,request_id='retry-2')),b'abcd')
            self.assertEqual(ledger.accepted,8)

    def test_unknown_content_length_and_redirect_validation(self):
        with tempfile.TemporaryDirectory() as td:
            ledger=acq.ByteLedger(Path(td)/'ledger.json',20)
            no_length=ChunkResponse(b'abcd',total=4); no_length.headers.pop('Content-Length')
            self.assertEqual(b''.join(acq.accounted_range('https://host/a',0,3,ledger,SequenceSession([no_length]))),b'abcd')
            redirect=Response(status=302,headers={'Location':'https://evil.example/file'},body=b'')
            with self.assertRaisesRegex(acq.AcquisitionError,'not allowlisted'):
                list(acq.accounted_range('https://host/a',4,7,ledger,SequenceSession([redirect,ChunkResponse(b'efgh',4,8)])))

    def test_simultaneous_ranges_share_one_ceiling(self):
        with tempfile.TemporaryDirectory() as td:
            ledger=acq.ByteLedger(Path(td)/'ledger.json',20); failures=[]
            def worker(i):
                body=b'12345'; sess=SequenceSession([ChunkResponse(body,0,5)])
                try: b''.join(acq.accounted_range(f'https://host/{i}',0,4,ledger,sess,request_id=str(i)))
                except acq.AcquisitionError as e: failures.append(str(e))
            workers=[threading.Thread(target=worker,args=(i,)) for i in range(6)]
            [w.start() for w in workers]; [w.join() for w in workers]
            self.assertEqual(ledger.accepted,20); self.assertEqual(len(failures),2)

    def test_interrupt_resume_restart_and_duplicate_requests_count(self):
        class Broken(ChunkResponse):
            def iter_content(self,chunk_size=None): yield b'ab'; raise OSError('connection dropped')
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'ledger.json'; ledger=acq.ByteLedger(path,20)
            with self.assertRaises(OSError): b''.join(acq.accounted_range('https://host/a',0,3,ledger,SequenceSession([Broken(b'abcd',total=4)])))
            self.assertEqual(ledger.accepted,2)
            restarted=acq.ByteLedger(path,20)
            sess=SequenceSession([ChunkResponse(b'abcd',total=4),ChunkResponse(b'abcd',total=4)])
            b''.join(acq.accounted_range('https://host/a',0,3,restarted,sess,request_id='resume'))
            b''.join(acq.accounted_range('https://host/a',0,3,restarted,sess,request_id='duplicate'))
            self.assertEqual(restarted.accepted,10)

    def test_concurrent_workers_and_ledger_corruption(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'ledger.json'; ledger=acq.ByteLedger(path,100)
            failures=[]
            def worker(i):
                try: ledger.accept(1,f'w{i}')
                except Exception as e: failures.append(e)
            threads=[threading.Thread(target=worker,args=(i,)) for i in range(40)]
            [t.start() for t in threads]; [t.join() for t in threads]
            self.assertFalse(failures); self.assertEqual(ledger.accepted,40)
            path.write_text('{broken',encoding='utf-8')
            with self.assertRaisesRegex(acq.AcquisitionError,'corrupt'):
                acq.ByteLedger(path,100)
    def test_http_range_and_no_range_server(self):
        with self.assertRaisesRegex(acq.AcquisitionError, 'use accounted_range'):
            acq.probe_range('https://public/item.tif', Session(Response()))

    def test_incorrect_content_range_and_short_body_rejected(self):
        with self.assertRaisesRegex(acq.AcquisitionError, 'use accounted_range'):
            acq.probe_range('u', Session(Response(headers={'Content-Range': 'bytes 1-2/3', 'Accept-Ranges': 'bytes'})))

    def test_corrupt_or_non_cog_tiff_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            bad=Path(td)/'bad.tif'; bad.write_bytes(b'not TIFF')
            with self.assertRaisesRegex(acq.AcquisitionError, 'COG verification failed'):
                acq.verify_cog(bad, {'total_bytes': 100})

    def test_rasterio_rejects_remote_and_virtual_paths(self):
        for uri in ('https://host/a.tif','/vsicurl/https://host/a.tif','/vsis3/bucket/a.tif'):
            with self.subTest(uri=uri), self.assertRaisesRegex(acq.AcquisitionError,'existing local files'):
                acq.verify_cog(uri,{})
            with self.subTest(uri=uri), self.assertRaisesRegex(acq.AcquisitionError,'existing local files'):
                acq.read_window(uri,Window(0,0,64,64),{})

    def test_byte_cap_and_unknown_length_rejected(self):
        with self.assertRaisesRegex(acq.AcquisitionError, 'malformed Content-Range'):
            with tempfile.TemporaryDirectory() as td:
                ledger=acq.ByteLedger(Path(td)/'ledger.json',10)
                class Unknown(ChunkResponse):
                    pass
                unknown=Unknown(b'abcd',total=4); unknown.headers['Content-Range']='bytes 0-3/*'
                list(acq.accounted_range('https://public/item',0,3,ledger,SequenceSession([unknown])))

    def test_empty_acquisition_run_has_no_asset_requests(self):
        with tempfile.TemporaryDirectory() as td:
            state=acq.run({'scenes': []},Path(td)/'run',limit=1,byte_cap=100,sleeper=lambda _:None)
            self.assertEqual(state['assets'],{})

    def test_nodata_transform_crs_and_dimensions_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'in.tif'
            with rasterio.open(p, 'w', driver='GTiff', height=64, width=64, count=1, dtype='uint16', crs='EPSG:32643', transform=from_origin(500000, 1700000, 20, 20), nodata=0, tiled=True, blockxsize=64, blockysize=64) as dst:
                x = np.ones((64, 64), dtype='uint16'); x[:10, :] = 0; dst.write(x, 1)
            arr, q = acq.read_window(p, Window(0, 0, 64, 64), {'crs': 'EPSG:32643'})
            self.assertEqual(q['nodata_pixels'], 640); self.assertEqual(arr.shape, (64, 64))
            self.assertEqual(q['nodata'], 0); self.assertEqual(q['transform'], [20, 0, 500000, 0, -20, 1700000])


if __name__ == '__main__': unittest.main()
