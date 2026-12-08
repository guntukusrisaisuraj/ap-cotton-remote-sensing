"""Local-only SCL masking and feature preparation for Phase 4 scene windows."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import numpy.ma as ma

class SceneProcessingError(ValueError): pass

def load_mask_policy(schema_path=None):
    path=Path(schema_path) if schema_path else Path(__file__).parent/"config"/"feature_schema.json"
    schema=json.loads(path.read_text(encoding="utf-8"))
    policy=schema.get("scl_mask_policy")
    if not isinstance(policy,dict) or policy.get("keep_classes")!=[4,5,6]:
        raise SceneProcessingError("feature schema lacks the required SCL keep classes [4,5,6]")
    return policy

def _grid_signature(grid):
    if not isinstance(grid,dict) or not all(k in grid for k in ("crs","transform","width","height")):
        raise SceneProcessingError("grid metadata must include CRS, transform, width and height")
    t=tuple(float(x) for x in grid["transform"])
    if not grid["crs"] or len(t)<6 or not np.isfinite(t[:6]).all() or abs(t[0]*t[4]-t[1]*t[3])<1e-15:
        raise SceneProcessingError("grid CRS or geotransform is missing or invalid")
    width,height=int(grid["width"]),int(grid["height"])
    if width<=0 or height<=0: raise SceneProcessingError("grid dimensions must be positive")
    return (str(grid["crs"]),t[:6],width,height)

def apply_scl_mask(scl, bands, scl_grid, band_grids, nodata_values=None, policy=None):
    policy=policy or load_mask_policy()
    keep=set(policy["keep_classes"])
    scl_ma=ma.asarray(scl)
    if scl_ma.ndim!=2: raise SceneProcessingError("SCL must be a two-dimensional single band")
    if set(bands)!=set(band_grids): raise SceneProcessingError("each reflectance band must have grid metadata")
    nodata_values=nodata_values or {}
    scl_invalid=ma.getmaskarray(scl_ma) | ~np.isin(scl_ma.data,list(keep))
    classes={int(k):int(np.count_nonzero((scl_ma.data==k)&~ma.getmaskarray(scl_ma))) for k in np.unique(scl_ma.data)}
    total=scl_ma.size
    out={}; qc={}
    sig=_grid_signature(scl_grid)
    for name,value in bands.items():
        if _grid_signature(band_grids[name])!=sig: raise SceneProcessingError(f"grid mismatch for band {name}; resampling is prohibited")
        arr=ma.asarray(value)
        if arr.ndim!=2 or arr.shape!=scl_ma.shape: raise SceneProcessingError(f"dimensions mismatch for band {name}")
        original_mask=ma.getmaskarray(arr).copy()
        nd=nodata_values.get(name)
        if nd is not None:
            try: original_mask |= np.isnan(arr.data) if np.isnan(nd) else (arr.data==nd)
            except TypeError: original_mask |= arr.data==nd
        combined=original_mask|scl_invalid
        out[name]=ma.array(arr.data,mask=combined,fill_value=arr.fill_value,copy=False)
        valid=int(np.count_nonzero(~combined)); count=total-valid
        cloud_count=sum(classes.get(k,0) for k in policy.get("cloud_classes",[8,9,10])); shadow_count=sum(classes.get(k,0) for k in policy.get("shadow_classes",[3])); nodata_count=int(np.count_nonzero(original_mask)); scl_nodata=int(np.count_nonzero(ma.getmaskarray(scl_ma)|(scl_ma.data==0)))
        qc[name]={"total_pixels":int(total),"valid_pixels":valid,"invalid_pixels":count,"scl_invalid_pixels":int(np.count_nonzero(scl_invalid)),"scl_nodata_pixels":scl_nodata,"nodata_or_input_mask_pixels":nodata_count,"scl_class_counts":classes,"cloud_pixels":cloud_count,"cloud_percent_of_total":100.0*cloud_count/total if total else None,"shadow_pixels":shadow_count,"shadow_percent_of_total":100.0*shadow_count/total if total else None,"cirrus_pixels":classes.get(10,0),"nodata_or_input_mask_percent":100.0*nodata_count/total if total else None,"scl_invalid_percent":100.0*int(np.count_nonzero(scl_invalid))/total if total else None,"valid_percent":100.0*valid/total if total else None,"nodata_value":nd}
    return out,qc

def calculate_indices(bands, reflection_scale=10000):
    required={"blue","green","red","rededge1","nir","swir16"}
    if not required.issubset(bands): raise SceneProcessingError(f"missing bands for indices: {sorted(required-set(bands))}")
    b={k:ma.asarray(v).astype(np.float64)/reflection_scale for k,v in bands.items()}
    def ratio(num,den):
        mask=ma.getmaskarray(num)|ma.getmaskarray(den)|(ma.getdata(den)==0)
        return ma.array(ma.getdata(num)/np.where(ma.getdata(den)==0,1,ma.getdata(den)),mask=mask)
    blue,green,red,nir,re,swir=b["blue"],b["green"],b["red"],b["nir"],b["rededge1"],b["swir16"]
    ndvi=ratio(nir-red,nir+red)
    evi_num=2.5*(nir-red); evi_den=nir+6*red-7.5*blue+1
    evi=ratio(evi_num,evi_den)
    savi=ratio(1.5*(nir-red),nir+red+0.5)
    return {"NDVI":ndvi,"EVI":evi,"SAVI":savi,"NDWI_Gao":ratio(nir-swir,nir+swir),"NDWI_McFeeters":ratio(green-nir,green+nir),"NDRE":ratio(nir-re,nir+re),"NDBI":ratio(swir-nir,swir+nir)}

def model_input(bands, indices, feature_order=None):
    feature_order=feature_order or json.loads((Path(__file__).parent/"config"/"feature_schema.json").read_text(encoding="utf-8"))["spectral_date_features"]
    aliases={"blue":"B2","green":"B3","red":"B4","rededge1":"B5","nir":"B8","nir08":"B8A","swir16":"B11","swir22":"B12"}
    values={aliases.get(k,k):v for k,v in bands.items()}; values.update(indices); arrays=[]
    for name in feature_order:
        if name not in values: raise SceneProcessingError(f"missing model input feature {name}")
        arrays.append(ma.asarray(values[name]))
    shape=arrays[0].shape
    if any(a.shape!=shape for a in arrays): raise SceneProcessingError("model input feature dimensions differ")
    valid=np.logical_and.reduce([~ma.getmaskarray(a)&np.isfinite(ma.getdata(a)) for a in arrays])
    matrix=np.column_stack([ma.getdata(a)[valid] for a in arrays])
    return matrix,valid

def predict_masked_rf(model, masked_bands, positive_class="cotton"):
    """Run an existing fitted estimator only for pixels valid across its declared features."""
    feature_order=list(getattr(model,"feature_names_in_",["B2","B3","B4","B8"]))
    matrix,valid=model_input(masked_bands,{},feature_order=feature_order)
    if feature_order!=["B2","B3","B4","B8"]: raise SceneProcessingError(f"existing RF feature contract is unexpected: {feature_order}")
    if not hasattr(model,"predict") or not hasattr(model,"predict_proba"): raise SceneProcessingError("existing RF must support predict and predict_proba")
    shape=next(iter(masked_bands.values())).shape
    labels=np.empty(shape,dtype=object); labels[:]=None
    probability=np.full(shape,np.nan,dtype=np.float32)
    if matrix.size:
        model_values=matrix
        if hasattr(model,"feature_names_in_"):
            try:
                import pandas as pd
                model_values=pd.DataFrame(matrix,columns=feature_order)
            except ImportError: pass
        predicted=model.predict(model_values); probs=model.predict_proba(model_values)
        classes=list(getattr(model,"classes_",[]))
        if positive_class not in classes: raise SceneProcessingError(f"model lacks requested class {positive_class!r}")
        labels[valid]=predicted; probability[valid]=probs[:,classes.index(positive_class)]
    return ma.array(labels,mask=~valid),ma.array(probability,mask=~valid),int(valid.sum())

def temporal_statistics(observations):
    stack=ma.stack([ma.asarray(x) for x in observations])
    return {"mean":ma.mean(stack,axis=0),"median":ma.median(stack,axis=0),"min":ma.min(stack,axis=0),"max":ma.max(stack,axis=0),"n_valid":np.sum(~ma.getmaskarray(stack),axis=0)}

def process_local_scene(scene_dir, asset_paths, grid_metadata, policy=None):
    """Read only local downloaded windows, mask all reflectance assets, write no files."""
    import rasterio
    scene_dir=Path(scene_dir).resolve(); bands={}; grids={}; nodata={}; output={}; scl_path=Path(asset_paths.get("scl", "")).resolve()
    if not scl_path.is_file() or scene_dir not in scl_path.parents: raise SceneProcessingError("SCL must be an existing local asset inside this scene output")
    with rasterio.open(scl_path) as src: scl=src.read(1,masked=True)
    for name,path in asset_paths.items():
        path=Path(path).resolve()
        if scene_dir not in path.parents or not path.is_file(): raise SceneProcessingError(f"asset {name} is not a local scene file")
        with rasterio.open(path) as src:
            if src.count!=1: raise SceneProcessingError(f"asset {name} must contain one band")
            arr=src.read(1,masked=True); grid={"crs":str(src.crs) if src.crs else None,"transform":tuple(src.transform)[:6],"width":src.width,"height":src.height}
            output[name] = {"array":arr,"grid":grid,"nodata":src.nodata}
        if name.lower() in ("scl","s2_scl"): continue
        bands[name.lower()]=output[name]["array"]; grids[name.lower()]=output[name]["grid"]; nodata[name.lower()]=output[name]["nodata"]
    scl_grid=output.get("scl",output.get("s2_scl"))
    if scl_grid is None: raise SceneProcessingError("SCL asset missing")
    masked,qc=apply_scl_mask(scl,bands,scl_grid["grid"],grids,nodata,policy)
    return masked,calculate_indices(masked),qc

def persist_products(output_dir, masked_bands, indices, source_profile, model_features=None):
    """Atomically persist masked local products and valid-only model matrix."""
    import os, tempfile
    import rasterio
    from rasterio.windows import Window
    root=Path(output_dir)
    if root.exists() and any(root.iterdir()): raise SceneProcessingError(f"derived output directory is nonempty; refusing overwrite: {root}")
    root.mkdir(parents=True,exist_ok=True)
    products={**{f"band_{k}":v for k,v in masked_bands.items()},**{f"index_{k}":v for k,v in indices.items()}}
    written={}
    for name,array in products.items():
        dest=root/f"{name}.tif"; fd,tmp=tempfile.mkstemp(prefix=dest.name,suffix=".tmp.tif",dir=root); os.close(fd)
        profile=dict(source_profile); profile.update(driver="GTiff",count=1,height=array.shape[0],width=array.shape[1],dtype=np.asarray(ma.getdata(array)).dtype.name)
        try:
            with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
                with rasterio.open(tmp,"w",**profile) as dst:
                    dst.write(np.asarray(ma.getdata(array),dtype=profile["dtype"]),1)
                    dst.write_mask((~ma.getmaskarray(array)).astype("uint8")*255)
            os.replace(tmp,dest); written[name]=dest
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    if model_features is not None:
        matrix,valid=model_features; rr,cc=np.nonzero(valid); dest=root/"model_inputs.npz"
        fd,tmp=tempfile.mkstemp(prefix=dest.name,suffix=".tmp.npz",dir=root); os.close(fd)
        try:
            with open(tmp,"wb") as f: np.savez_compressed(f,features=matrix,row=rr,col=cc,valid_mask=valid); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,dest); written["model_inputs"]=dest
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    return written

def persist_rf_outputs(output_dir, labels, cotton_probability, source_profile, model_sha256):
    """Write preliminary existing-RF outputs with explicit nodata and model provenance."""
    import os, tempfile
    import rasterio
    root=Path(output_dir)/"rf_inference"
    if root.exists() and any(root.iterdir()): raise SceneProcessingError(f"RF output directory is nonempty; refusing overwrite: {root}")
    root.mkdir(parents=True,exist_ok=True)
    classes=set(str(x) for x in ma.asarray(labels).compressed())
    if not classes.issubset({"cotton","other"}): raise SceneProcessingError(f"unexpected RF labels: {sorted(classes)}")
    valid=~ma.getmaskarray(labels)
    label_data=np.full(labels.shape,255,dtype="uint8")
    if valid.any(): label_data[valid]=np.where(ma.getdata(labels)[valid]=="cotton",1,0).astype("uint8")
    probability=ma.asarray(cotton_probability)
    if probability.shape!=labels.shape or not np.array_equal(ma.getmaskarray(probability),ma.getmaskarray(labels)): raise SceneProcessingError("RF class/probability output masks differ")
    written={}
    for key,data,dtype,nodata,tags in (
        ("classification",label_data,"uint8",255,{"class_0":"other","class_1":"cotton"}),
        ("cotton_probability",np.asarray(ma.getdata(probability),dtype="float32"),"float32",-9999.0,{"probability_semantics":"RandomForestClassifier predict_proba for cotton; uncalibrated and not AP validated"}),
    ):
        dest=root/f"{key}.tif";fd,tmp=tempfile.mkstemp(prefix=dest.name,suffix=".tmp.tif",dir=root);os.close(fd)
        profile=dict(source_profile);profile.update(driver="GTiff",count=1,height=data.shape[0],width=data.shape[1],dtype=dtype,nodata=nodata)
        if key=="cotton_probability": data=np.where(valid,data,nodata).astype(dtype)
        try:
            with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
                with rasterio.open(tmp,"w",**profile) as dst:
                    dst.write(data,1);dst.write_mask(valid.astype("uint8")*255);dst.update_tags(model_sha256=model_sha256,model_training_origin="Central Asian baseline; not AP validated",**tags)
            os.replace(tmp,dest);written[key]=dest
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    return written
