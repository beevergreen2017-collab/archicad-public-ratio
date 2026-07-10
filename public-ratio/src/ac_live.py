#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Live zone reader over the Archicad 29 JSON API (port 19723).

Discipline (per archicad-mcp skill):
  * Every wrapper object goes through .to_dict(); never attribute-walk.
  * Properties are resolved BY NAME at runtime, never by cached index.
  * Batches of 50 zones per API call.
  * ACConnection.connect() returns None when Archicad is closed; that is
    the NOT_CONNECTED state, not an error.
  * Only one JSON API connection at a time (this panel vs MCP server).

Classification carrier (v0.3):
  classify reference supports three forms:
    "Group/Name" or "Name"            -> read as a Property
    "classification:<system name>"    -> read via a Classification System
                                         (GetClassificationsOfElements)
    "gdl:<parameter name>"            -> read a zone stamp GDL parameter
                                         via the Tapir Add-On command
                                         GetGDLParametersOfElements.
                                         NOTE: <parameter name> is the
                                         ASCII internal GDL name, not the
                                         localized description shown in
                                         the settings dialog; use
                                         list_gdl_params.py to find it.
  Zones with no value return None (-> unclassified downstream).
"""

from typing import Callable, Dict, List, Optional, Tuple

BATCH = 50
DEF_BATCH = 80
GDL_BATCH = 20
CLASSIFICATION_PREFIX = "classification:"
GDL_PREFIX = "gdl:"
TAPIR_PREFIX = "tapir:"

_NULL_STATUS = ("notAvailable", "notEvaluated", "userUndefined")


def extract_value(pv_dict):
    vo = pv_dict.get("propertyValue", {})
    if vo.get("status", "") in _NULL_STATUS:
        return None
    val = vo.get("value", vo.get("displayValue", None))
    if isinstance(val, dict):
        return val.get("displayValue", val.get("nonLocalizedValue",
                                               str(val)))
    return val


def find_key(obj, key, depth=0):
    """Recursively locate the first value under `key` in nested
    dict/list structures. Wrapper .to_dict() shapes drift between API
    builds; never assume exact nesting."""
    if depth > 8:
        return None
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = find_key(v, key, depth + 1)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_key(v, key, depth + 1)
            if r is not None:
                return r
    return None


def parse_stories_map(resp):
    """{story index: story name} from a Tapir GetStories-like response.
    Defensive against shape drift; empty dict when unparseable."""
    out = {}
    stories = find_key(resp, "stories")
    if not isinstance(stories, list):
        return out
    for s in stories:
        if not isinstance(s, dict):
            continue
        body = s.get("story", s)
        if not isinstance(body, dict):
            continue
        idx = None
        for k in ("index", "floorIndex", "storyIndex", "level"):
            v = body.get(k)
            if isinstance(v, int) and not isinstance(v, bool):
                idx = v
                break
        name = None
        for k in ("name", "uName", "storyName"):
            v = body.get(k)
            if isinstance(v, str) and v:
                name = v
                break
        if idx is not None and name:
            out[idx] = name
    return out


# Story-height boundary anchor (SYA4, D-SYA1.10). ASCII by construction so the
# 層高 read path stays CJK-free (R-enc); idx_FS is resolved by this NAME at
# runtime, never hardcoded.
FS_ANCHOR_NAME = "FS"


def parse_story_heights(resp, anchor_name=FS_ANCHOR_NAME):
    """{story index: floor-to-floor height} from a Tapir GetStories-like
    response, FS-boundary (SYA4, D-SYA1.10).

    height_by_index[i] = level[next] - level[i] over the stories strictly above
    the anchor (name == anchor_name), sorted ascending by `level`. The topmost
    kept story has no story above it, so it is absent from the map (undefined
    height); S_massing never includes it. Returns {} when the response is
    unparseable or the anchor is absent - a read failure kept distinct from a
    real 0 height, so the caller degrades (rows carry height=None) rather than
    reporting a wrong number. Join is by story_index, never by the (dirty) name.
    """
    stories = find_key(resp, "stories")
    if not isinstance(stories, list):
        return {}
    parsed = []                                  # [(index, name, level)]
    for s in stories:
        if not isinstance(s, dict):
            continue
        body = s.get("story", s)
        if not isinstance(body, dict):
            continue
        idx = None
        for k in ("index", "floorIndex", "storyIndex"):   # NOT "level"
            v = body.get(k)
            if isinstance(v, int) and not isinstance(v, bool):
                idx = v
                break
        name = None
        for k in ("name", "uName", "storyName"):
            v = body.get(k)
            if isinstance(v, str) and v:
                name = v
                break
        lvl = body.get("level")
        if isinstance(lvl, bool) or not isinstance(lvl, (int, float)):
            lvl = None
        if idx is not None:
            parsed.append((idx, name, lvl))
    idx_fs = next((i for (i, n, _l) in parsed if n == anchor_name), None)
    if idx_fs is None:
        return {}
    kept = sorted([(i, l) for (i, n, l) in parsed
                   if i > idx_fs and l is not None],
                  key=lambda t: t[1])
    out = {}
    for j in range(len(kept) - 1):
        out[kept[j][0]] = round(kept[j + 1][1] - kept[j][1], 4)
    return out


def element_floor_index(entry):
    """floor/home-story index from one GetDetailsOfElements entry."""
    if not isinstance(entry, dict):
        return None
    for k in ("floorIndex", "homeStoryIndex", "storyIndex"):
        v = find_key(entry, k)
        if isinstance(v, int) and not isinstance(v, bool):
            return v
    return None


def element_guid(e):
    """Extract the guid from an element wrapper, tolerant of both
    {"guid": ...} (ElementId.to_dict()) and {"elementId": {"guid": ...}}
    (ElementIdArrayItem.to_dict()) shapes."""
    try:
        d = e.to_dict()
    except Exception:
        return ""
    if not isinstance(d, dict):
        return ""
    if isinstance(d.get("guid"), str):
        return d["guid"]
    inner = d.get("elementId")
    if isinstance(inner, dict) and isinstance(inner.get("guid"), str):
        return inner["guid"]
    g = find_key(d, "guid")
    return g if isinstance(g, str) else ""


def walk_classification_items(node, out: Dict[str, str]):
    """Flatten a classification item tree into {item guid: label}.
    Label = item id if non-empty else name. Handles both
    {"classificationItem": {...}} and flat dict shapes."""
    if not isinstance(node, dict):
        return
    ci = node.get("classificationItem", node)
    if not isinstance(ci, dict):
        return
    item_id_obj = ci.get("classificationItemId") or {}
    guid = item_id_obj.get("guid") if isinstance(item_id_obj, dict) \
        else None
    label = ci.get("id") or ci.get("name")
    if guid and label:
        out[guid] = str(label)
    for ch in ci.get("children") or []:
        walk_classification_items(ch, out)


def label_from_element_classification(elem_dict, guid_to_label):
    """Extract the assigned item label for one element from a
    GetClassificationsOfElements result dict. None = unclassified or
    error entry."""
    ids = find_key(elem_dict, "classificationIds")
    if not ids:
        return None
    first = ids[0] if isinstance(ids, list) else ids
    item = find_key(first, "classificationItemId")
    guid = item.get("guid") if isinstance(item, dict) else None
    if not guid:
        return None
    return guid_to_label.get(guid, guid)


def gdl_param_value(elem_entry, param_name):
    """Extract one GDL parameter value from a per-element entry of a
    GetGDLParametersOfElements response. Known shapes:
      A) {"parameters": [{"name": ..., "type": ..., "value": ...}, ...]}
      B) {"<name>": <value>} or {"<name>": {"value": ...}}
    Returns None when the parameter is absent."""
    if not isinstance(elem_entry, dict):
        return None
    params = elem_entry.get("parameters")
    if isinstance(params, list):
        for p in params:
            if isinstance(p, dict) and p.get("name") == param_name:
                return p.get("value", p.get("displayValue"))
        return None
    v = elem_entry.get(param_name)
    if isinstance(v, dict):
        return v.get("value", v.get("displayValue"))
    return v


def iter_gdl_params(elem_entry):
    """Yield (name, value) for every parameter in a per-element entry,
    tolerant of both known shapes."""
    if not isinstance(elem_entry, dict):
        return
    params = elem_entry.get("parameters")
    if isinstance(params, list):
        for p in params:
            if isinstance(p, dict) and p.get("name") is not None:
                yield (str(p.get("name")),
                       p.get("value", p.get("displayValue")))
        return
    for k, v in elem_entry.items():
        if isinstance(v, dict):
            yield (str(k), v.get("value", v.get("displayValue")))
        else:
            yield (str(k), v)


class ACLive:
    def __init__(self):
        self.conn = None
        self.acc = None
        self.act = None
        self._name_to_pid = None  # property name -> propertyId
        self._stories_resp = None  # memoized GetStories resp (per read pass)

    # -------------------------------------------------- connection
    def connect(self) -> bool:
        try:
            from archicad import ACConnection
        except ImportError:
            raise RuntimeError(
                "archicad package not installed (pip install archicad)")
        if self.conn is not None:
            try:
                if self.acc.IsAlive():
                    return True
            except Exception:
                pass
            self.conn = None
            self.acc = None
            self.act = None
            self._name_to_pid = None
        conn = ACConnection.connect()
        if conn is None:
            return False
        self.conn = conn
        self.acc = conn.commands
        self.act = conn.types
        return True

    # -------------------------------------------------- property map
    def _build_property_map(self,
                            progress: Optional[Callable[[str], None]] = None):
        if self._name_to_pid is not None:
            return
        acc = self.acc
        all_pids = acc.GetAllPropertyIds()
        name_map: Dict[str, object] = {}
        for start in range(0, len(all_pids), DEF_BATCH):
            chunk = all_pids[start:start + DEF_BATCH]
            defs_raw = acc.GetDetailsOfProperties(chunk)
            for i, d in enumerate(defs_raw):
                dd = d.to_dict().get("propertyDefinition", {})
                name = dd.get("name")
                group = dd.get("group", {}).get("name", "")
                if not name:
                    continue
                name_map[name] = chunk[i]
                name_map["%s/%s" % (group, name)] = chunk[i]
            if progress:
                progress("property scan %d/%d"
                         % (min(start + DEF_BATCH, len(all_pids)),
                            len(all_pids)))
        self._name_to_pid = name_map

    def resolve_property(self, name: str):
        self._build_property_map()
        return self._name_to_pid.get(name)

    def list_property_names(self) -> List[str]:
        self._build_property_map()
        return sorted(self._name_to_pid.keys())

    # -------------------------------------------------- classification
    def list_classification_systems(self) -> List[Tuple[str, str]]:
        """[(name, guid), ...] of all classification systems."""
        out = []
        for s in self.acc.GetAllClassificationSystems():
            d = s.to_dict()
            name = find_key(d, "name")
            sid = find_key(d, "classificationSystemId")
            guid = sid.get("guid") if isinstance(sid, dict) else None
            if name and guid:
                out.append((str(name), guid))
        return out

    def _load_classification(self, system_name: str):
        systems = self.list_classification_systems()
        guids = [g for (n, g) in systems if n == system_name]
        if not guids:
            raise RuntimeError(
                "classification system not found: %s (available: %s)"
                % (system_name,
                   ", ".join(n for (n, _) in systems) or "<none>"))
        sys_id = self.act.ClassificationSystemId(guids[0])
        try:
            sys_arr = self.act.ClassificationSystemIdArrayItem(sys_id)
        except Exception:
            sys_arr = sys_id
        guid_to_label: Dict[str, str] = {}
        for it in self.acc.GetAllClassificationsInSystem(sys_id):
            walk_classification_items(it.to_dict(), guid_to_label)
        if not guid_to_label:
            raise RuntimeError(
                "classification system '%s' has no items" % system_name)
        return sys_arr, guid_to_label

    def _classify_batch(self, batch, sys_arr, guid_to_label):
        acc = self.acc
        try:
            raw = acc.GetClassificationsOfElements(batch, [sys_arr])
        except Exception:
            wrapped = [self.act.ElementIdArrayItem(e) for e in batch]
            raw = acc.GetClassificationsOfElements(wrapped, [sys_arr])
        labels = []
        for r in raw:
            labels.append(
                label_from_element_classification(r.to_dict(),
                                                  guid_to_label))
        return labels

    # -------------------------------------------------- tapir / gdl
    def _addon_cmd(self, cmd_name):
        last = None
        for ns in ("TapirCommand", "AdditionalJSONCommands"):
            try:
                cid = self.act.AddOnCommandId(ns, cmd_name)
                if self.acc.IsAddOnCommandAvailable(cid):
                    return cid
            except Exception as e:
                last = e
        raise RuntimeError(
            "Add-On command %s not available - install the Tapir Add-On "
            "(Options > Add-On Manager), restart Archicad, retry%s"
            % (cmd_name, (" [%s]" % last) if last else ""))

    def get_gdl_parameters(self, guids):
        """Raw per-element GDL parameter entries for the given zone
        guids, via Tapir GetGDLParametersOfElements."""
        cid = self._addon_cmd("GetGDLParametersOfElements")
        payload = {"elements": [{"elementId": {"guid": g}}
                                for g in guids]}
        resp = self.acc.ExecuteAddOnCommand(cid, payload)
        if not isinstance(resp, dict):
            try:
                resp = resp.to_dict()
            except Exception:
                resp = {}
        arr = find_key(resp, "gdlParametersOfElements")
        return arr if isinstance(arr, list) else []

    def _gdl_batch(self, guids, param_name):
        arr = self.get_gdl_parameters(guids)
        labels = [gdl_param_value(e, param_name) for e in arr]
        while len(labels) < len(guids):
            labels.append(None)
        return labels

    def _stories_response(self):
        """The Tapir GetStories response, fetched once per read pass and
        memoized so the story-name map and the story heights share a SINGLE
        live call (GetStories x1, D-SYA1.12). None when unavailable; a failed
        fetch is not cached, so a transient miss retries rather than poisoning
        the other consumer. Reset at read_zones entry."""
        if self._stories_resp is not None:
            return self._stories_resp
        try:
            cid = self._addon_cmd("GetStories")
        except RuntimeError:
            return None
        try:
            resp = self.acc.ExecuteAddOnCommand(cid, {})
        except Exception:
            return None
        if not isinstance(resp, dict):
            try:
                resp = resp.to_dict()
            except Exception:
                return None
        self._stories_resp = resp
        return resp

    def get_stories_map(self):
        """{index: name} via Tapir GetStories; {} when unavailable."""
        resp = self._stories_response()
        return parse_stories_map(resp) if resp is not None else {}

    def get_story_heights(self):
        """{index: floor-to-floor height} via the SAME memoized GetStories
        response (no extra live call, D-SYA1.12); {} when unavailable so the
        caller degrades to height=None. Best-effort DECORATION (SYA4)."""
        resp = self._stories_response()
        return parse_story_heights(resp) if resp is not None else {}

    def _details_floor_batch(self, guids):
        """floor index per zone via Tapir GetDetailsOfElements."""
        cid = self._addon_cmd("GetDetailsOfElements")
        payload = {"elements": [{"elementId": {"guid": g}}
                                for g in guids]}
        resp = self.acc.ExecuteAddOnCommand(cid, payload)
        if not isinstance(resp, dict):
            try:
                resp = resp.to_dict()
            except Exception:
                resp = {}
        arr = find_key(resp, "detailsOfElements")
        if not isinstance(arr, list):
            arr = []
        idxs = [element_floor_index(e) for e in arr]
        while len(idxs) < len(guids):
            idxs.append(None)
        return idxs

    # -------------------------------------------------- zones
    def read_zones(self, area_property: str, classify_ref: str,
                   balcony_property=None,
                   story_property: Optional[str] = None,
                   category_property: Optional[str] = None,
                   unit_gdl_param: Optional[str] = None,
                   htype_property: Optional[str] = None,
                   massing_binding: Optional[Dict[str, str]] = None,
                   progress: Optional[Callable[[str], None]] = None
                   ) -> List[dict]:
        """Return [{"guid", "area", "class_value", "balcony"}, ...]
        for all zones.

        classify_ref: property name, "classification:<system name>",
        or "gdl:<parameter name>".
        balcony_property: None, a single ref, or a LIST of refs; each
        ref is a property name or "gdl:<parameter name>". All resolved
        values are SUMMED per zone (e.g. balcony + other balcony).
        Zones where no balcony ref yields a value get balcony=None.
        story_property: optional property whose value labels the story
        (breakdown grouping); unit_gdl_param: optional GDL parameter
        carrying the unit/household id (extracted from the same Tapir
        pass as the balcony, zero extra API cost).
        GDL reads go through the Tapir Add-On in batches of GDL_BATCH.
        """
        acc = self.acc
        # invalidate the memoized GetStories resp: each refresh is one read
        # pass, so the story map + heights derive from ONE fresh live call.
        self._stories_resp = None
        area_pid = self.resolve_property(area_property)
        if area_pid is None:
            raise RuntimeError(
                "property not found in project: %s "
                "(run discovery / fix live_binding)" % area_property)

        if balcony_property is None:
            bal_refs = []
        elif isinstance(balcony_property, str):
            bal_refs = [balcony_property]
        else:
            bal_refs = [str(r) for r in balcony_property]
        bal_prop_pids = []
        bal_gdl_names = []
        for ref in bal_refs:
            if ref.startswith(GDL_PREFIX):
                bal_gdl_names.append(ref[len(GDL_PREFIX):].strip())
            else:
                pid = self.resolve_property(ref)
                if pid is None:
                    raise RuntimeError(
                        "balcony property not found in project: %s "
                        "(fix live_binding.balcony_area_property; use "
                        "'gdl:<name>' for zone stamp parameters)" % ref)
                bal_prop_pids.append(pid)

        use_cls = classify_ref.startswith(CLASSIFICATION_PREFIX)
        use_gdl = classify_ref.startswith(GDL_PREFIX)
        cls_pid = None
        gdl_name = None
        sys_arr = None
        guid_to_label = None
        if use_cls:
            system_name = classify_ref[len(CLASSIFICATION_PREFIX):].strip()
            sys_arr, guid_to_label = self._load_classification(system_name)
        elif use_gdl:
            gdl_name = classify_ref[len(GDL_PREFIX):].strip()
        else:
            cls_pid = self.resolve_property(classify_ref)
            if cls_pid is None:
                raise RuntimeError(
                    "property not found in project: %s (run discovery / "
                    "fix live_binding; use 'classification:<system name>' "
                    "for classification systems or 'gdl:<param name>' "
                    "for zone stamp GDL parameters)" % classify_ref)

        story_pid = None
        story_tapir = False
        story_names = {}
        if story_property:
            if story_property.startswith(TAPIR_PREFIX):
                story_tapir = True
                self._addon_cmd("GetDetailsOfElements")  # fail fast
                story_names = self.get_stories_map()
            else:
                story_pid = self.resolve_property(story_property)
                if story_pid is None:
                    raise RuntimeError(
                        "story property not found in project: %s "
                        "(fix live_binding.story_property, or use "
                        "'tapir:floorIndex' to read the home story via "
                        "the Tapir Add-On)" % story_property)
        cat_pid = None
        if category_property:
            cat_pid = self.resolve_property(category_property)
            if cat_pid is None:
                raise RuntimeError(
                    "category property not found in project: %s "
                    "(fix live_binding.category_overrides.property)"
                    % category_property)

        # consumer-parameterized: unit-mix sets live_binding.htype_property to
        # pull the unit-type (htype) dimension by name (ADR-U1-1 D-U1.4);
        # public-ratio leaves it None -> this projection is byte-identical.
        htype_pid = None
        if htype_property:
            htype_pid = self.resolve_property(htype_property)
            if htype_pid is None:
                raise RuntimeError(
                    "htype property not found in project: %s "
                    "(fix live_binding.htype_property)" % htype_property)

        # massing_binding: consumer-parameterized projection extension (SYA,
        # massing-result-1). A {field_key: property name} map; each value is
        # read by name in the same single pass and projected onto the zone row
        # under field_key. None -> byte-identical for public-ratio / unit-mix.
        # Plain property names only; loud fail if a name is absent (no silent
        # wrong number), mirroring the area/classify property contract.
        # massing_binding refs are property names by default; a "gdl:"-prefixed
        # value is read from the zone GDL stamp instead (building / 戶號標記
        # 計數 = TAI_* stamp params), MIRRORING the balcony gdl: split above.
        # Carrier stays in the ref string (ADR-005 / carrier-independence) -> no
        # new binding block; property refs keep the plain-name contract.
        massing_keys: List[str] = []
        massing_pids = []
        gdl_massing_keys: List[str] = []
        gdl_massing_names: List[str] = []
        if massing_binding:
            for mkey, mref in massing_binding.items():
                if mref.startswith(GDL_PREFIX):
                    gdl_massing_keys.append(mkey)
                    gdl_massing_names.append(mref[len(GDL_PREFIX):].strip())
                else:
                    mpid = self.resolve_property(mref)
                    if mpid is None:
                        raise RuntimeError(
                            "massing property not found in project: %s=%s "
                            "(fix live_binding.massing_binding)" % (mkey, mref))
                    massing_keys.append(mkey)
                    massing_pids.append(mpid)

        need_gdl = (use_gdl or bool(bal_gdl_names) or bool(unit_gdl_param)
                    or bool(gdl_massing_names))
        if need_gdl:
            self._addon_cmd("GetGDLParametersOfElements")  # fail fast

        pids = [area_pid]
        cls_idx = None
        if cls_pid is not None:
            pids.append(cls_pid)
            cls_idx = len(pids) - 1
        bal_idx0 = len(pids)
        pids.extend(bal_prop_pids)
        story_idx = None
        if story_pid is not None:
            pids.append(story_pid)
            story_idx = len(pids) - 1
        cat_idx = None
        if cat_pid is not None:
            pids.append(cat_pid)
            cat_idx = len(pids) - 1
        htype_idx = None
        if htype_pid is not None:
            pids.append(htype_pid)
            htype_idx = len(pids) - 1
        massing_idx0 = len(pids)
        pids.extend(massing_pids)

        zones_raw = acc.GetElementsByType("Zone")
        elem_ids = [z.elementId for z in zones_raw]
        step = GDL_BATCH if need_gdl else BATCH
        out: List[dict] = []
        for start in range(0, len(elem_ids), step):
            batch = elem_ids[start:start + step]
            guids = [element_guid(e) for e in batch]
            vals_raw = acc.GetPropertyValuesOfElements(batch, pids)
            gdl_entries = (self.get_gdl_parameters(guids)
                           if need_gdl else None)
            floor_idxs = (self._details_floor_batch(guids)
                          if story_tapir else None)
            cls_labels = (self._classify_batch(batch, sys_arr,
                                               guid_to_label)
                          if use_cls else None)
            for zi, vw in enumerate(vals_raw):
                pvals = vw.to_dict().get("propertyValues", [])
                area = extract_value(pvals[0]) if len(pvals) > 0 else None
                gdl_entry = None
                if gdl_entries is not None and zi < len(gdl_entries):
                    gdl_entry = gdl_entries[zi]
                if use_cls:
                    cls = cls_labels[zi] if zi < len(cls_labels) else None
                elif use_gdl:
                    cls = (gdl_param_value(gdl_entry, gdl_name)
                           if gdl_entry is not None else None)
                else:
                    cls = (extract_value(pvals[cls_idx])
                           if cls_idx is not None and len(pvals) > cls_idx
                           else None)
                bal_total = 0.0
                bal_seen = False
                for k in range(len(bal_prop_pids)):
                    idx = bal_idx0 + k
                    v = (extract_value(pvals[idx])
                         if len(pvals) > idx else None)
                    try:
                        fv = float(v) if v is not None else None
                    except (TypeError, ValueError):
                        fv = None
                    if fv is not None:
                        bal_total += fv
                        bal_seen = True
                if bal_gdl_names and gdl_entry is not None:
                    for nm in bal_gdl_names:
                        v = gdl_param_value(gdl_entry, nm)
                        try:
                            fv = float(v) if v is not None else None
                        except (TypeError, ValueError):
                            fv = None
                        if fv is not None:
                            bal_total += fv
                            bal_seen = True
                bal = bal_total if bal_seen else None
                story_index = None
                if story_tapir:
                    fi = (floor_idxs[zi]
                          if floor_idxs and zi < len(floor_idxs) else None)
                    story_index = fi
                    story = (story_names.get(fi, "idx %d" % fi)
                             if fi is not None else None)
                else:
                    story = (extract_value(pvals[story_idx])
                             if story_idx is not None
                             and len(pvals) > story_idx else None)
                cat = (extract_value(pvals[cat_idx])
                       if cat_idx is not None
                       and len(pvals) > cat_idx else None)
                htype = (extract_value(pvals[htype_idx])
                         if htype_idx is not None
                         and len(pvals) > htype_idx else None)
                unit = (gdl_param_value(gdl_entry, unit_gdl_param)
                        if unit_gdl_param and gdl_entry is not None
                        else None)
                try:
                    area = float(area) if area is not None else None
                except (TypeError, ValueError):
                    area = None
                row = {"guid": guids[zi], "area": area,
                       "balcony": bal,
                       "story": (str(story) if story is not None
                                 else None),
                       "story_index": story_index,
                       "category": (str(cat) if cat is not None
                                    else None),
                       "htype": (str(htype) if htype is not None
                                 else None),
                       "unit": (str(unit) if unit not in (None, "")
                                else None),
                       "class_value": (str(cls) if cls is not None
                                       else None)}
                # massing_binding projection (raw values; massing.py coerces).
                for k in range(len(massing_keys)):
                    idx = massing_idx0 + k
                    row[massing_keys[k]] = (extract_value(pvals[idx])
                                            if len(pvals) > idx else None)
                # gdl: massing refs project from the GDL entry (parallel carrier,
                # W1) - mirrors the balcony gdl: read; None when unreadable.
                for k in range(len(gdl_massing_keys)):
                    row[gdl_massing_keys[k]] = (
                        gdl_param_value(gdl_entry, gdl_massing_names[k])
                        if gdl_entry is not None else None)
                out.append(row)
            if progress:
                progress("zones %d/%d"
                         % (min(start + step, len(elem_ids)),
                            len(elem_ids)))
        return out
