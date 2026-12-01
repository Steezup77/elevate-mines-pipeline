"""CLI.

  python -m emrender index  <footage_dir>                 # write <footage_dir>/library.json
  python -m emrender sheets <footage_dir>                 # contact sheets for review / tagging
  python -m emrender plan   job.json  -o spec.json         # auto-plan an edit
  python -m emrender build  spec.json -o out/ --routes premiere,aftereffects,ffmpeg [--preview]
  python -m emrender run    job.json  -o out/ [--routes ...] [--preview]   # plan + build
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import captions as C
from . import library as L
from .spec import EditSpec


def build(spec: EditSpec, out: str, routes, preview: bool = False) -> dict:
    os.makedirs(out, exist_ok=True)
    spec.to_json(os.path.join(out, "spec.json"))
    caps = C.render_all(spec, os.path.join(out, "captions"))
    res = {"spec": os.path.join(out, "spec.json")}
    if "premiere" in routes:
        from .adapters.premiere import build_xml
        res["premiere"] = build_xml(spec, caps, os.path.join(out, f"{spec.id}_premiere.xml"))
    if "aftereffects" in routes:
        from .adapters.aftereffects import build_jsx
        res["aftereffects"] = build_jsx(spec, os.path.join(out, f"{spec.id}_aftereffects.jsx"))
    if "ffmpeg" in routes:
        from .adapters.ffmpeg import render
        for f in spec.formats:
            name = f"{spec.id}_{f}{'_preview' if preview else ''}.mp4"
            res[f"ffmpeg_{f}"] = render(spec, f, caps, os.path.join(out, name), os.path.join(out, "_work", f),
                                        scale=(1 / 3 if preview else 1.0), crf=(26 if preview else 18))
    json.dump(res, open(os.path.join(out, "outputs.json"), "w"), indent=1)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(prog="emrender")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("index"); p.add_argument("folder")
    p = sub.add_parser("sheets"); p.add_argument("folder"); p.add_argument("-o", default=None)
    p = sub.add_parser("plan"); p.add_argument("job"); p.add_argument("-o", required=True)
    for name in ("build", "run"):
        p = sub.add_parser(name); p.add_argument("input"); p.add_argument("-o", required=True)
        p.add_argument("--routes", default="premiere,aftereffects,ffmpeg"); p.add_argument("--preview", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "index":
        items = L.index_folder(a.folder, os.path.join(a.folder, "library.json"))
        print(json.dumps({"clips": len(items), "excluded": sum(1 for i in items if i.get("exclude"))}))
    elif a.cmd == "sheets":
        items = L.index_folder(a.folder)
        print("\n".join(L.contact_sheets(items, a.o or os.path.join(a.folder, "_sheets"))))
    elif a.cmd == "plan":
        from .planner import plan
        spec = plan(json.load(open(a.job)))
        spec.to_json(a.o)
        print(json.dumps({"shots": len(spec.shots), "captions": len(spec.captions), "duration": spec.duration,
                          "validation": spec.meta.get("validation", [])}))
    else:
        routes = [r.strip() for r in a.routes.split(",") if r.strip()]
        if a.cmd == "run":
            from .planner import plan
            spec = plan(json.load(open(a.input)))
        else:
            spec = EditSpec.load(a.input)
        errs = spec.validate()
        if errs:
            print("spec problems:\n  " + "\n  ".join(errs), file=sys.stderr)
        print(json.dumps(build(spec, a.o, routes, a.preview), indent=1))


if __name__ == "__main__":
    main()
