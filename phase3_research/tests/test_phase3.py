import sys,tempfile,unittest
from pathlib import Path
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from model_experiments import spatial_split,model_zoo,train
from area_estimation import estimate

class Phase3Tests(unittest.TestCase):
 def test_spatial_blocks_do_not_leak(self):
  rows=[]
  for i in range(40): rows.append({'normalized_label':'Cotton' if i%2 else 'Non-cotton','spatial_block_id':f'b{i//2}','field_id':str(i)})
  d=pd.DataFrame(rows); a,b,c=spatial_split(d); groups=[set(d.iloc[x].spatial_block_id) for x in (a,b,c)]
  self.assertFalse(groups[0]&groups[1]); self.assertFalse(groups[0]&groups[2]); self.assertFalse(groups[1]&groups[2])
 def test_model_algorithms_available(self): self.assertIn('random_forest',model_zoo()); self.assertIn('extra_trees',model_zoo())
 def test_area_requires_reference_outcomes(self):
  with self.assertRaises(ValueError): estimate(pd.DataFrame([{'stratum':'a','mapped_area_ha':10,'sample_weight':1,'reference_cotton':None}]),.04)
 def test_training_blocks_small_data(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'input.csv'; pd.DataFrame([{'label':'cotton','verification_status':'expert_verified','spatial_block_id':'one','field_id':'f1'}]).to_csv(p,index=False)
   out=Path(d)/'out'; r=train(p,out); self.assertTrue(r['status'].startswith('blocked')); self.assertFalse(r['training_performed'])
if __name__=='__main__':unittest.main()
