import gzip
import io
import json
import struct
import zipfile

import slpk


def gz(obj):
    return gzip.compress(json.dumps(obj).encode("utf-8"))


def build_archive():
    layer = {"layerType": "3DObject", "version": "1.7", "name": "test",
             "attributeStorageInfo": [
                 {"key": "f_0", "name": "OBJECTID", "attributeValues": {"valueType": "OID"}},
                 {"key": "f_1", "name": "Height", "attributeValues": {"valueType": "Float64"}},
                 {"key": "f_2", "name": "Name", "ordering": ["attributeByteCounts", "attributeValues"],
                  "attributeValues": {"valueType": "String"}}],
             "fields": [{"name": "Height", "type": "esriFieldTypeDouble"}]}
    node = {"version": "x", "children": [{"id": "1"}], "featureData": [{"href": "./features/0"}],
            "attributeData": [{"href": f"./attributes/f_{k}/0"} for k in range(3)]}
    feats = {"featureData": [{"id": 1, "mbb": [55.1, 25.1, 0, 55.2, 25.2, 30]}, {"id": 2, "mbb": [55.3, 25.3, 0, 55.4, 25.4, 12]}]}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("3dSceneLayer.json.gz", gz(layer))
        zf.writestr("nodes/root/3dNodeIndexDocument.json.gz", gz(node))
        zf.writestr("nodes/root/features/0.json.gz", gz(feats))
        zf.writestr("nodes/root/attributes/f_0/0.bin.gz", gzip.compress(struct.pack("<I2I", 2, 1, 2)))
        zf.writestr("nodes/root/attributes/f_1/0.bin.gz", gzip.compress(struct.pack("<II", 2, 0) + struct.pack("<2d", 12.5, 99.0)))
        zf.writestr("nodes/root/attributes/f_2/0.bin.gz", gzip.compress(struct.pack("<II", 2, 5) + struct.pack("<2I", 2, 3) + b"A\0BC\0"))
    buf.seek(0)
    return zipfile.ZipFile(buf)


def test_parse_attribute_numeric_with_and_without_alignment_padding_and_strings():
    f64 = {"attributeValues": {"valueType": "Float64"}}
    assert slpk.parse_attribute(struct.pack("<II", 2, 0) + struct.pack("<2d", 1.5, 2.5), f64) == [1.5, 2.5]   # avec remplissage
    assert slpk.parse_attribute(struct.pack("<I", 2) + struct.pack("<2d", 1.5, 2.5), f64) == [1.5, 2.5]       # sans
    assert slpk.parse_attribute(struct.pack("<I3i", 3, -1, 0, 7), {"attributeValues": {"valueType": "Int32"}}) == [-1, 0, 7]
    s = struct.pack("<II", 2, 5) + struct.pack("<2I", 2, 3) + b"A\0BC\0"
    assert slpk.parse_attribute(s, {"attributeValues": {"valueType": "String"}}) == ["A", "BC"]


def test_read_member_handles_gz_and_plain_names():
    zf = build_archive()
    assert slpk.read_json(zf, "3dSceneLayer.json")["layerType"] == "3DObject"
    assert slpk.read_member(zf, "nodes/absent/x.json") is None
    assert slpk.node_ids(zf) == ["root"]


def test_inspect_archive_reports_fields_samples_and_values():
    rep = slpk.inspect_archive(build_archive())
    assert rep["nodes"] == 1 and rep["layer"]["layerType"] == "3DObject"
    assert [a["name"] for a in rep["attribute_fields"]] == ["OBJECTID", "Height", "Name"]
    s = rep["samples"][0]
    assert s["features_count"] == 2 and s["features_head"][0]["mbb"][5] == 30
    assert s["attributes_present"]["Height"]["head"] == [12.5, 99.0]
    assert s["attributes_present"]["Name"]["head"] == ["A", "BC"]
    assert s["attributes_present"]["OBJECTID"]["head"] == [1, 2]
