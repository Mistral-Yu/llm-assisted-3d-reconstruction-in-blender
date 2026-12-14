"""Print coordinate and export settings recorded in a RealityScan or RealityCapture model sidecar."""

import argparse
import json
from math import isfinite
from pathlib import Path
import re
import xml.etree.ElementTree as ET


def read_document(path):
    raw = path.read_bytes()
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        # RealityCapture can emit consecutive Model and ModelExport elements.
        fragment = re.sub(rb"^\s*<\?xml\s+[^?]*\?>", b"", raw.removeprefix(b"\xef\xbb\xbf"))
        return ET.fromstring(b"<ExportInfo>" + fragment + b"</ExportInfo>")


def unique_record(root, tag):
    records = [node for node in root.iter() if node.tag.rsplit("}", 1)[-1] == tag]
    if len(records) > 1:
        raise ValueError(f"multiple {tag} records")
    return records[0] if records else None


def values(text, count, name):
    result = [float(value) for value in text.split()]
    if len(result) != count or not all(isfinite(value) for value in result):
        raise ValueError(f"{name} must contain {count} finite values")
    return result


def inspect(path):
    root = read_document(path)
    model = unique_record(root, "Model")
    export = unique_record(root, "ModelExport")
    if model is None and export is None:
        raise ValueError("missing Model or ModelExport record")
    report = {}
    if model is not None:
        matrix = model.get("transformToModel")
        child = unique_record(model, "transformToModel")
        if child is not None and matrix is not None:
            raise ValueError("ambiguous transformToModel attribute and element")
        if child is not None:
            matrix = child.text or ""
        row = dict(model.attrib)
        if matrix is not None:
            flat = values(matrix, 16, "transformToModel")
            if any(abs(a - b) > 1e-9 for a, b in zip(flat[12:], (0, 0, 0, 1), strict=True)):
                raise ValueError("transformToModel is not an affine 4×4 matrix")
            row["transformToModel"] = [flat[i:i + 4] for i in range(0, 16, 4)]
        wkt = unique_record(model, "globalCoordinateSystemWkt")
        if wkt is not None:
            row["globalCoordinateSystemWkt"] = (wkt.text or "").strip()
        report["model"] = row
    if export is not None:
        vector_settings = ("settingsAnchor", "settingsRotation", "settingsScale")
        axis_settings = ("settingsScalex", "settingsScaley", "settingsScalez")
        settings = {}
        for key in ("exportCoordinateSystemType", "formatAndVersionUID"):
            if key in export.attrib:
                settings[key] = export.attrib[key]
        for key in vector_settings:
            if key in export.attrib:
                settings[key] = values(export.attrib[key], 3, key)
        for key in axis_settings:
            if key in export.attrib:
                settings[key] = values(export.attrib[key], 1, key)[0]
        report["export"] = settings
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("info", type=Path, help="model .rsInfo/.rcInfo or ModelExport XML profile")
    args = parser.parse_args()
    try:
        print(json.dumps(inspect(args.info), indent=2, allow_nan=False))
    except (ValueError, OSError, ET.ParseError) as error:
        parser.exit(2, f"inspect_realityscan_info: {error}\n")


if __name__ == "__main__":
    main()
