import contextlib,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import phase4_acquisition as acq


class Phase4D1CLITests(unittest.TestCase):
 def make_state(self,root,accepted=0,limit=100,state_bytes=None,assets=None):
  ledger=acq.ByteLedger(Path(root)/'byte_ledger.json',limit)
  if accepted:ledger.accept(accepted,'test-range')
  return {'schema':'phase4_metered_window_acquisition_v1','byte_cap':limit,'selected_scene_count':1,'selected_scene_ids':['S1'],'assets':assets or {},'run_accepted_response_body_bytes':accepted if state_bytes is None else state_bytes}

 def test_successful_cli_summary_reads_authoritative_ledger(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);manifest=root/'manifest.json';manifest.write_text(json.dumps({'scenes':[]}),encoding='utf-8')
   out=io.StringIO()
   with contextlib.redirect_stdout(out):code=acq.main(['--manifest',str(manifest),'--out',str(root/'run'),'--limit','12','--byte-cap','100'])
   summary=json.loads(out.getvalue());self.assertEqual(code,0);self.assertEqual(summary['selected_scene_count'],0);self.assertEqual(summary['run_accepted_response_body_bytes'],0)
   self.assertEqual(summary['byte_limit'],100);self.assertEqual(summary['status'],'complete')

 def test_cli_reports_nonzero_ledger_bytes_and_selected_scenes(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);outdir=root/'run';outdir.mkdir();state=self.make_state(outdir,accepted=17)
   state['selected_scene_count']=2;state['selected_scene_ids']=['S1','S2']
   manifest=root/'manifest.json';manifest.write_text('{"scenes":[]}',encoding='utf-8');stdout=io.StringIO()
   with patch.object(acq,'run',return_value=state),contextlib.redirect_stdout(stdout):code=acq.main(['--manifest',str(manifest),'--out',str(outdir)])
   summary=json.loads(stdout.getvalue());self.assertEqual(code,0);self.assertEqual(summary['selected_scene_count'],2);self.assertEqual(summary['run_accepted_response_body_bytes'],17)

 def test_missing_corrupt_and_mismatched_ledgers_fail_closed(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);state=self.make_state(root)
   (root/'byte_ledger.json').unlink()
   with self.assertRaisesRegex(acq.AcquisitionError,'missing'):acq.build_cli_summary(state,root/'byte_ledger.json')
   (root/'byte_ledger.json').write_text('{invalid',encoding='utf-8')
   with self.assertRaisesRegex(acq.AcquisitionError,'corrupt'):acq.build_cli_summary(state,root/'byte_ledger.json')
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);state=self.make_state(root,accepted=7,state_bytes=6)
   with self.assertRaisesRegex(acq.AcquisitionError,'mismatch'):acq.build_cli_summary(state,root/'byte_ledger.json')

 def test_missing_accounting_snapshot_never_defaults_to_zero(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);state=self.make_state(root);state.pop('run_accepted_response_body_bytes')
   with self.assertRaisesRegex(acq.AcquisitionError,'snapshot is missing'):acq.build_cli_summary(state,root/'byte_ledger.json')

 def test_zero_byte_summary_and_ceiling_blocked_summary(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);state=self.make_state(root,assets={})
   summary=acq.build_cli_summary(state,root/'byte_ledger.json');self.assertEqual(summary['run_accepted_response_body_bytes'],0)
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);state=self.make_state(root,accepted=10,limit=10,assets={'S1/B04':{'scene_id':'S1','status':'failed','error':'request exceeds remaining byte budget'}})
   summary=acq.build_cli_summary(state,root/'byte_ledger.json')
   self.assertEqual(summary['status'],'incomplete');self.assertTrue(summary['byte_limit_reached']);self.assertEqual(summary['run_accepted_response_body_bytes'],10)
   manifest=root/'manifest.json';manifest.write_text('{"scenes":[]}',encoding='utf-8');stdout=io.StringIO()
   with patch.object(acq,'run',return_value=state),contextlib.redirect_stdout(stdout):code=acq.main(['--manifest',str(manifest),'--out',str(root)])
   self.assertEqual(code,2);self.assertTrue(json.loads(stdout.getvalue())['byte_limit_reached'])

 def test_cli_failure_reporting_and_scene_count_cap(self):
  self.assertEqual(acq.DEFAULT_CAP,2*1024**3);self.assertEqual(acq.DEFAULT_LIMIT,12)
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);manifest=root/'manifest.json';manifest.write_text('{"scenes":[]}',encoding='utf-8');output=io.StringIO()
   with patch.object(acq,'run',side_effect=acq.AcquisitionError('preflight failure')),contextlib.redirect_stdout(output):code=acq.main(['--manifest',str(manifest),'--out',str(root/'run')])
   self.assertEqual(code,2);self.assertEqual(json.loads(output.getvalue())['status'],'failed')
   with self.assertRaisesRegex(acq.AcquisitionError,'scene limit'):
    acq.run({'scenes':[{'id':str(i),'assets':{}} for i in range(13)]},root/'thirteen',limit=13,byte_cap=100)
   with self.assertRaisesRegex(acq.AcquisitionError,'byte cap'):
    acq.run({'scenes':[]},root/'oversized',limit=1,byte_cap=acq.DEFAULT_CAP+1)

 def test_existing_output_and_unmetered_legacy_resume_are_preserved(self):
  manifest={'scenes':[{'id':'S1','datetime':'2024-06-01','window':{'col_off':0,'row_off':0},'assets':{'B04':'https://example.test/a.tif'}}]}
  with tempfile.TemporaryDirectory() as td:
   root=Path(td)/'run';(root/'scenes'/'S1').mkdir(parents=True);target=root/'scenes'/'S1'/'B04.tif';target.write_bytes(b'keep')
   with self.assertRaisesRegex(acq.AcquisitionError,'no byte ledger'):
    acq.run(manifest,root,limit=1,byte_cap=100)
   self.assertEqual(target.read_bytes(),b'keep')
  with tempfile.TemporaryDirectory() as td:
   root=Path(td)/'run';root.mkdir();(root/'acquisition_manifest.json').write_text(json.dumps({'schema':'phase4_window_acquisition_v2'}),encoding='utf-8')
   with self.assertRaisesRegex(acq.AcquisitionError,'unsafe resume'):
    acq.run({'scenes':[]},root,limit=1,byte_cap=100)


if __name__=='__main__':unittest.main()
