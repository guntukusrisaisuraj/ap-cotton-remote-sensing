"""Small pure helpers for map selection and candidate point presentation."""
def selected_candidate_id(event, allowed_ids):
    selection=getattr(event,"selection",None)
    if selection is None and isinstance(event,dict): selection=event.get("selection",{})
    if not isinstance(selection,dict): return None
    for objects in (selection.get("objects") or {}).values():
        if isinstance(objects,list):
            for obj in objects:
                if isinstance(obj,dict) and obj.get("candidate_id") in allowed_ids: return obj["candidate_id"]
    return None


def selected_feature_id(event, layer_id, property_name, allowed_ids):
    """Resolve a selected GeoJSON feature ID from a PyDeck event safely."""
    selection=getattr(event,"selection",None)
    if selection is None and isinstance(event,dict): selection=event.get("selection",{})
    if not isinstance(selection,dict): return None
    objects=(selection.get("objects") or {}).get(layer_id,[])
    for feature in objects if isinstance(objects,list) else []:
        if not isinstance(feature,dict): continue
        props=feature.get("properties",feature)
        value=props.get(property_name) if isinstance(props,dict) else None
        if value in allowed_ids: return value
    return None
