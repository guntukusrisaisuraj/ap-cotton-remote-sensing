"""Evaluate a frozen AP model on an explicit independent field set."""
from __future__ import annotations
import argparse,json
from pathlib import Path
import numpy as np,pandas as pd,joblib
from sklearn.metrics import accuracy_score,precision_recall_fscore_support,confusion_matrix,roc_auc_score,average_precision_score,balanced_accuracy_score

def evaluate(model_path:Path,data_path:Path,out:Path):
 d=pd.read_csv(data_path); out.mkdir(parents=True,exist_ok=False)
 if 'split' not in d or not (d.split=='test').any(): raise ValueError('frozen independent test fields are required')
 test=d[d.split=='test']
 if test.field_id.duplicated().any(): raise ValueError('test field IDs must be unique')
 model=joblib.load(model_path); features=list(getattr(model,'feature_names_in_',[])) or ['NDVI_mean']; missing=sorted(set(features)-set(test.columns))
 if missing: raise ValueError(f'missing test features: {missing}')
 y=test.label.eq('cotton').astype(int); p=model.predict(test[features]); prob=model.predict_proba(test[features])[:,1] if hasattr(model,'predict_proba') else None
 pr,rc,f1,_=precision_recall_fscore_support(y,p,labels=[0,1],zero_division=0); cm=confusion_matrix(y,p,labels=[0,1]); tn,fp,fn,tp=cm.ravel();
 report={'status':'evaluated_independent_test_fields','test_fields':len(test),'accuracy':accuracy_score(y,p),'balanced_accuracy':balanced_accuracy_score(y,p),'specificity':tn/(tn+fp) if tn+fp else None,'class_metrics':{'non_cotton':{'precision':float(pr[0]),'recall':float(rc[0]),'f1':float(f1[0])},'cotton':{'precision':float(pr[1]),'recall':float(rc[1]),'f1':float(f1[1])}},'confusion_matrix':cm.tolist(),'roc_auc':roc_auc_score(y,prob) if prob is not None and y.nunique()==2 else None,'pr_auc':average_precision_score(y,prob) if prob is not None and y.nunique()==2 else None,'independent_test_used_for_model_selection':False,'area_metrics':'not calculated from convenience sample'}
 (out/'evaluation.json').write_text(json.dumps(report,indent=2),encoding='utf-8');return report
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--model',required=True,type=Path);ap.add_argument('--test-data',required=True,type=Path);ap.add_argument('--out',required=True,type=Path);a=ap.parse_args();print(json.dumps(evaluate(a.model,a.test_data,a.out),indent=2))
if __name__=='__main__':main()
