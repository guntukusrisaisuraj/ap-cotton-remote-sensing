from __future__ import annotations
import argparse,json
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.ensemble import RandomForestClassifier,ExtraTreesClassifier,HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score,precision_recall_fscore_support,confusion_matrix,roc_auc_score,average_precision_score,balanced_accuracy_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.base import clone
import joblib

BASE=Path(__file__).resolve().parent
FEATURES=["NDVI_mean"]
def spatial_split(df):
    if "spatial_block_id" not in df: raise ValueError("spatial_block_id is required")
    if df.spatial_block_id.nunique()<6: raise ValueError("need >=6 independent spatial blocks")
    y=df.normalized_label.eq("Cotton").astype(int); groups=df.spatial_block_id
    for seed in range(100):
        outer=GroupShuffleSplit(n_splits=1,test_size=.2,random_state=seed); trv,te=next(outer.split(df,y,groups))
        if y.iloc[te].nunique()<2 or y.iloc[trv].nunique()<2: continue
        inner=GroupShuffleSplit(n_splits=1,test_size=.25,random_state=seed+100); tr,va=next(inner.split(df.iloc[trv],y.iloc[trv],groups.iloc[trv]))
        tr,va=trv[tr],trv[va]
        if y.iloc[tr].nunique()==2 and y.iloc[va].nunique()==2:return tr,va,te
    raise ValueError("could not form class-complete group splits")
def model_zoo():
    zoo={"random_forest":RandomForestClassifier(n_estimators=400,class_weight="balanced",random_state=2026,n_jobs=-1),"extra_trees":ExtraTreesClassifier(n_estimators=400,class_weight="balanced",random_state=2026,n_jobs=-1),"hist_gradient_boosting":make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler(),HistGradientBoostingClassifier(random_state=2026))}
    try:
        from xgboost import XGBClassifier
        zoo["xgboost"]=XGBClassifier(n_estimators=400,max_depth=5,learning_rate=.04,subsample=.85,colsample_bytree=.85,eval_metric="logloss",random_state=2026,n_jobs=-1)
    except ImportError: pass
    try:
        from lightgbm import LGBMClassifier
        zoo["lightgbm"]=LGBMClassifier(n_estimators=400,random_state=2026,verbosity=-1)
    except ImportError: pass
    return zoo
def train(dataset:Path,out:Path):
    out.mkdir(parents=True,exist_ok=False); df=pd.read_csv(dataset)
    if not {"label","spatial_block_id","verification_status","field_id"}.issubset(df): raise ValueError("validated labels and spatial_block_id are required")
    eligible=df.label.isin(["cotton","non-cotton"]) & df.verification_status.isin(["expert_verified","officially_verified"])
    d=df[eligible].copy(); d['normalized_label']=d.label.map({'cotton':'Cotton','non-cotton':'Non-cotton'}); counts=d.normalized_label.value_counts().to_dict()
    blocks=d.groupby('normalized_label').spatial_block_id.nunique().to_dict()
    if len(counts)!=2 or min(counts.values())<30 or min(blocks.values(),default=0)<3:
        report={"status":"blocked_insufficient_verified_spatial_references","eligible_rows":len(d),"class_counts":counts,"spatial_blocks":int(d.spatial_block_id.nunique()),"spatial_blocks_by_class":blocks,"training_performed":False,"available_algorithms":list(model_zoo())}
        (out/"training_status.json").write_text(json.dumps(report,indent=2),encoding="utf-8"); return report
    tr,va,te=spatial_split(d); X=d[FEATURES]; y=d.normalized_label.eq("Cotton").astype(int); results={}
    for name,proto in model_zoo().items():
        estimator=clone(proto); estimator.fit(X.iloc[tr],y.iloc[tr]); p=estimator.predict(X.iloc[te]); prob=estimator.predict_proba(X.iloc[te])[:,1] if hasattr(estimator,"predict_proba") else None; pr,rc,f1,_=precision_recall_fscore_support(y.iloc[te],p,average=None,labels=[0,1],zero_division=0)
        results[name]={"accuracy":accuracy_score(y.iloc[te],p),"balanced_accuracy":balanced_accuracy_score(y.iloc[te],p),"class_metrics":{"Non-cotton":{"precision":float(pr[0]),"recall":float(rc[0]),"f1":float(f1[0])},"Cotton":{"precision":float(pr[1]),"recall":float(rc[1]),"f1":float(f1[1])}},"confusion_matrix":confusion_matrix(y.iloc[te],p,labels=[0,1]).tolist(),"roc_auc":roc_auc_score(y.iloc[te],prob) if prob is not None and y.iloc[te].nunique()==2 else None,"pr_auc":average_precision_score(y.iloc[te],prob) if prob is not None and y.iloc[te].nunique()==2 else None,"independent_test_fields":len(te)}
        estimator.fit(X.iloc[np.r_[tr,va]],y.iloc[np.r_[tr,va]]); joblib.dump(estimator,out/f"{name}.joblib")
    report={"status":"completed_spatial_holdout_experiment","seed":2026,"features":FEATURES,"class_counts":counts,"split_field_ids":{"train":d.iloc[tr].field_id.astype(str).tolist(),"validation":d.iloc[va].field_id.astype(str).tolist(),"test":d.iloc[te].field_id.astype(str).tolist()},"results":results,"test_set_used_for_model_selection":False,"note":"Tiny pilot support is not statewide accuracy; independent external season/district data remain necessary."}
    (out/"experiment_report.json").write_text(json.dumps(report,indent=2),encoding="utf-8"); return report
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--dataset",required=True,type=Path); ap.add_argument("--out",required=True,type=Path); a=ap.parse_args(); r=train(a.dataset,a.out); print(json.dumps({k:r[k] for k in ("status","eligible_rows","class_counts","training_performed") if k in r}));
    if r["status"].startswith("blocked"): raise SystemExit(2)
if __name__=="__main__":main()
