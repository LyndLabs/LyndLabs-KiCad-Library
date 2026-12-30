#!/usr/bin/env python3
"""LyndLabs KiCad library helper.

Run with no arguments for an interactive menu; or drive it with subcommands.

  # New symbol  -> symbol + footprint + placeholder .step, all cross-linked
  lyndlabs_new.py symbol --category Connector-JST --vendor JST --item PH-2.0-2P --ref J

  # Copy an existing symbol for modification (optionally its footprint too)
  lyndlabs_new.py copy --from Wio-LR1121 --category RF --item LR1121-Mod --with-footprint

  # Design block with named variants (one schematic, one layout per variant)
  lyndlabs_new.py block --group Displays --item SSD1306 --tag 128x64 --variants Front Back

Naming: library carries the house/category (LyndLabs-<Category>); item names are
assembled as [vendor_]item[_tag][_variant] (separator configurable, default '_').
Pass --org to also embed 'LyndLabs' in the item name (redundant with the library,
off by default).
"""
import argparse, os, shutil, sys, json
import kicad_lib as K

REF_BY_CAT = {
    "Connector": "J", "Connector-JST": "J", "Connector-USB": "J", "Connector-Card": "J",
    "Connector-Coaxial": "J", "Connector-FPC": "J", "Connector-Audio": "J",
    "LED": "D", "Microcontroller": "U", "RF": "U", "Module": "U", "Sensor": "U",
    "Package": "U", "Crystal": "Y", "Inductor": "L", "Motor": "M",
    "Button": "SW", "Buzzer-Speaker": "LS", "Display": "DS", "TestPoint": "TP",
}

def lib_for(category):
    return "LyndLabs-" + category.strip().lstrip("-")

def known_categories():
    cats = set()
    sd, fd = K.P("symbols"), K.P("footprints")
    if os.path.isdir(sd):
        for f in os.listdir(sd):
            if f.startswith("LyndLabs-") and f.endswith(".kicad_sym"):
                cats.add(f[len("LyndLabs-"):-len(".kicad_sym")])
    if os.path.isdir(fd):
        for f in os.listdir(fd):
            if f.startswith("LyndLabs-") and f.endswith(".pretty"):
                cats.add(f[len("LyndLabs-"):-len(".pretty")])
    return sorted(cats)

def all_symbols():
    """[(symbol_name, lib_base, lib_path)] across every symbol library."""
    out = []
    sd = K.P("symbols")
    if os.path.isdir(sd):
        for f in sorted(os.listdir(sd)):
            if f.endswith(".kicad_sym"):
                p = os.path.join(sd, f)
                for n in K.list_symbols(p):
                    out.append((n, f[:-len(".kicad_sym")], p))
    return out

# ---------------------------------------------------------------- operations
def create_symbol(category, item, vendor="", variant="", org=False, ref=None,
                  datasheet="", desc="", smd=False, fp_name=None, sep="_",
                  source=None, copy_footprint=False):
    lib = lib_for(category)
    orgtok = "LyndLabs" if org else ""
    name = K.build_name(vendor, item, variant, orgtok, sep=sep)
    fp_name = K.clean(fp_name) if fp_name else name
    ref = ref or REF_BY_CAT.get(category, "U")

    sym_path = K.P("symbols", lib + ".kicad_sym")
    fp_dir = K.P("footprints", lib + ".pretty")
    fp_path = os.path.join(fp_dir, fp_name + ".kicad_mod")
    step_name = fp_name + ".step"
    step_path = K.P("3dmodels", lib + ".3dshapes", step_name)
    fp_id = f"{lib}:{fp_name}"
    model = K.model_uri(lib, step_name)

    if K.symbol_exists(sym_path, name):
        raise SystemExit(f"symbol '{name}' already exists in {lib}.kicad_sym")

    # symbol
    if source:
        src_name, _, src_path = source
        block = K.extract_symbol_block(src_path, src_name)
        if not block:
            raise SystemExit(f"source symbol '{src_name}' not found")
        block = K.rename_symbol_block(block, src_name, name, new_value=name)
        block = K.set_block_footprint(block, fp_id)
    else:
        block = K.symbol_block(name, ref=ref, value=name, footprint=fp_id,
                               datasheet=datasheet, descr=desc)
    K.insert_symbol(sym_path, block)

    # footprint (copy source's if asked and available, else placeholder)
    made_fp = False
    if source and copy_footprint:
        s_fp = _source_footprint_path(source)
        if s_fp and os.path.exists(s_fp):
            os.makedirs(fp_dir, exist_ok=True)
            txt = open(s_fp).read()
            import re as _re
            txt = _re.sub(r'\(footprint\s+"[^"]*"', f'(footprint "{fp_name}"', txt, count=1)
            if "(model " in txt:
                txt = _re.sub(r'\(model\s+"[^"]*"', f'(model "{model}"', txt, count=1)
            else:  # source had no 3D model: add a link to the placeholder
                blk = (f'\t(model "{model}"\n\t\t(offset (xyz 0 0 0))\n'
                       f'\t\t(scale (xyz 1 1 1))\n\t\t(rotate (xyz 0 0 0))\n\t)\n')
                k = txt.rstrip().rfind(')')
                txt = txt[:k] + blk + txt[k:]
            open(fp_path, "w").write(txt)
            made_fp = True
    if not made_fp:
        os.makedirs(fp_dir, exist_ok=True)
        open(fp_path, "w").write(K.footprint_file(fp_name, descr=desc, model_path=model, smd=smd))

    made_step = K.write_step_placeholder(step_path)
    new_sym = K.upsert_lib_table("sym", lib, f"LyndLabs {category} library")
    new_fp = K.upsert_lib_table("fp", lib, f"LyndLabs {category} library")

    print("created symbol :", f"{lib}:{name}")
    print("created fp     :", fp_id, f"({os.path.relpath(fp_path, K.REPO)})")
    print("model link     :", model, "" if made_step else "(existing)")
    print("step file      :", os.path.relpath(step_path, K.REPO),
          "(placeholder - replace with real geometry)" if made_step else "(existing)")
    if new_sym: print("registered     : sym-lib-table ->", lib)
    if new_fp:  print("registered     : fp-lib-table  ->", lib)

def _source_footprint_path(source):
    """Resolve a copied symbol's Footprint property to a file in our footprints/."""
    src_name, _, src_path = source
    block = K.extract_symbol_block(src_path, src_name) or ""
    import re as _re
    m = _re.search(r'\(property "Footprint" "([^"]*)"', block)
    if not m or ":" not in m.group(1):
        return None
    libnick, fpn = m.group(1).split(":", 1)
    return K.P("footprints", libnick + ".pretty", fpn + ".kicad_mod")

def create_block(group, item, variants, vendor="", tag="", org=False,
                 desc="", keywords="", sep="-", with_pcb=True):
    glib = group if group.startswith("LyndLabs-") else "LyndLabs-" + group
    orgtok = "LyndLabs" if org else ""
    made = []
    for v in variants:
        name = K.build_name(vendor, item, v, orgtok, tag=tag, sep=sep)
        fields = {"Part": K.clean(item), "Variant": K.clean(v)}
        if tag: fields["Tag"] = K.clean(tag)
        if vendor: fields["Vendor"] = K.clean(vendor)
        d = K.make_block(glib, name, fields=fields,
                         description=desc or f"{item} {tag} {v} variant. Empty scaffold.",
                         keywords=keywords or f"{item} {tag} {v}".strip(),
                         with_pcb=with_pcb)
        made.append((name, d))
    new = K.upsert_lib_table("blk", glib, f"LyndLabs {group} design blocks")
    for name, d in made:
        print("created block  :", f"{glib} :: {name}", f"({os.path.relpath(d, K.REPO)})")
    if new: print("registered     : design-block-lib-table ->", glib)

def sync_block_schematic(group, item, tag="", source=None, variants=None,
                         sch_version=None, sch_date=None, sep="-"):
    """Copy one canonical schematic into every layout variant of a block.

    NON-KiCad-native: KiCad binds one schematic + <=1 layout per .kicad_block, so a
    single schematic shared across layout variants is a LyndLabs convention. The
    canonical schematic lives under block-sources/<lib>/<stem>.kicad_sch; this stamps
    a byte copy (with a stable per-variant root UUID) into each <stem>-<variant> block.
    Layout (.kicad_pcb) files are never touched. Locked (KiCad-open) blocks are skipped.
    """
    glib = group if group.startswith("LyndLabs-") else "LyndLabs-" + group
    stem = sep.join([t for t in (K.clean(item), K.clean(tag)) if t])
    src = source or K.source_sch_path(glib, stem)
    if not os.path.exists(src):
        raise SystemExit(f"canonical schematic not found: {os.path.relpath(src, K.REPO)}\n"
                         f"  create it first (author the schematic, then copy it there).")
    targets = K.find_variant_blocks(glib, stem, sep=sep, only=variants)
    if not targets:
        raise SystemExit(f"no variant blocks found for {glib} :: {stem}{sep}*")

    src_text = open(src).read()
    print("source schematic:", os.path.relpath(src, K.REPO))
    for bname, variant, bdir in targets:
        if K.block_is_locked(bdir):
            print("  SKIPPED (KiCad open / locked):", bname)
            continue
        sch_path = os.path.join(bdir, bname + ".kicad_sch")
        text = K.set_root_uuid(src_text, K.stable_uuid(glib + "/" + bname))
        open(sch_path, "w").write(text)
        K.stamp_schematic_fields(os.path.join(bdir, bname + ".json"),
                                 sch_version=sch_version, sch_date=sch_date)
        tail = f" (Sch_Version={sch_version})" if sch_version else ""
        print("  synced ->", f"{variant}{tail}")

# ---------------------------------------------------------------- interactive
def ask(prompt, default=""):
    s = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return s or default

def confirm(prompt, default=False):
    d = "Y/n" if default else "y/N"
    s = input(f"{prompt} [{d}]: ").strip().lower()
    return default if not s else s.startswith("y")

def pick_category():
    cats = known_categories()
    print("\nExisting categories:")
    for i, c in enumerate(cats, 1):
        print(f"  {i:2}) {c}")
    print("   0) <new category>")
    sel = ask("Choose category number or type a new name")
    if sel == "0" or not sel.isdigit():
        if sel.isdigit():
            return ask("New category name (e.g. Connector-Molex)")
        return sel or ask("New category name (e.g. Connector-Molex)")
    i = int(sel)
    return cats[i - 1] if 1 <= i <= len(cats) else ask("New category name")

def menu_symbol(copy=False):
    source = None
    if copy:
        syms = all_symbols()
        if not syms:
            print("no existing symbols to copy"); return
        print("\nExisting symbols:")
        for i, (n, lib, _) in enumerate(syms, 1):
            print(f"  {i:2}) {lib}:{n}")
        i = int(ask("Copy which number"))
        source = syms[i - 1]
        print(f"copying {source[1]}:{source[0]}")
    category = pick_category()
    vendor = ask("Vendor (optional, e.g. JST/Molex)")
    item = ask("Item / part (e.g. PH-2.0-2P)")
    variant = ask("Variant (optional, e.g. SMD/TH/RA)")
    sep = ask("Separator for the name", "_")
    org = confirm("Embed 'LyndLabs' in the part name too (redundant)?", False)
    ref = ask("Reference designator prefix", REF_BY_CAT.get(category, "U"))
    datasheet = ask("Datasheet URL (optional)")
    desc = ask("Description (optional)")
    smd = confirm("SMD footprint (else through-hole)?", False)
    fp_name = ask("Footprint name (blank = same as symbol)")
    copy_fp = confirm("Also copy the source footprint?", True) if copy else False
    create_symbol(category, item, vendor, variant, org, ref, datasheet, desc, smd,
                  fp_name or None, sep, source=source, copy_footprint=copy_fp)

def menu_block():
    group = ask("Block library group", "Displays")
    vendor = ask("Vendor (optional)")
    item = ask("Item / part (e.g. SSD1306)")
    tag = ask("Tag (optional, e.g. resolution 128x64)")
    sep = ask("Separator", "-")
    org = confirm("Embed 'LyndLabs' in the block name?", False)
    n = int(ask("How many layout variants", "2"))
    variants = [ask(f"  name of variant {k+1}", ["Front", "Back"][k] if k < 2 else "") for k in range(n)]
    variants = [v for v in variants if v]
    with_pcb = confirm("Include a .kicad_pcb layout per variant?", True)
    create_block(group, item, variants, vendor, tag, org, sep=sep, with_pcb=with_pcb)

def menu_sync():
    group = ask("Block library group", "Displays")
    item = ask("Item / part (e.g. SH1106)")
    tag = ask("Tag (optional, e.g. 128x64)")
    sep = ask("Separator", "-")
    sv = ask("Schematic version to stamp (optional, e.g. 1.0.0)")
    sync_block_schematic(group, item, tag, sch_version=sv or None, sep=sep)

def menu():
    while True:
        print("\nLyndLabs KiCad library helper")
        print("  1) New symbol (+ footprint + placeholder STEP)")
        print("  2) Copy an existing symbol for modification")
        print("  3) New design block with named variants")
        print("  4) Sync canonical schematic into a block's layout variants")
        print("  q) quit")
        c = input("> ").strip().lower()
        try:
            if c == "1": menu_symbol(copy=False)
            elif c == "2": menu_symbol(copy=True)
            elif c == "3": menu_block()
            elif c == "4": menu_sync()
            elif c in ("q", "quit", "exit", ""): return
            else: print("?")
        except (KeyboardInterrupt, EOFError):
            print(); return
        except Exception as e:
            print("error:", e)

# ---------------------------------------------------------------- cli
def main():
    ap = argparse.ArgumentParser(description="LyndLabs KiCad library helper (no args = menu)")
    sub = ap.add_subparsers(dest="cmd")

    s = sub.add_parser("symbol", help="new symbol + footprint + placeholder STEP")
    s.add_argument("--category", required=True)
    s.add_argument("--vendor", default=""); s.add_argument("--item", required=True)
    s.add_argument("--variant", default=""); s.add_argument("--ref", default=None)
    s.add_argument("--datasheet", default=""); s.add_argument("--desc", default="")
    s.add_argument("--fp-name", default=None); s.add_argument("--sep", default="_")
    s.add_argument("--org", action="store_true"); s.add_argument("--smd", action="store_true")

    c = sub.add_parser("copy", help="copy an existing symbol for modification")
    c.add_argument("--from", dest="src", required=True, help="source symbol name")
    c.add_argument("--from-lib", default=None, help="source library base (disambiguate)")
    c.add_argument("--category", required=True)
    c.add_argument("--vendor", default=""); c.add_argument("--item", required=True)
    c.add_argument("--variant", default=""); c.add_argument("--ref", default=None)
    c.add_argument("--datasheet", default=""); c.add_argument("--desc", default="")
    c.add_argument("--fp-name", default=None); c.add_argument("--sep", default="_")
    c.add_argument("--org", action="store_true"); c.add_argument("--smd", action="store_true")
    c.add_argument("--with-footprint", action="store_true")

    b = sub.add_parser("block", help="design block with named variants")
    b.add_argument("--group", required=True); b.add_argument("--item", required=True)
    b.add_argument("--vendor", default=""); b.add_argument("--tag", default="")
    b.add_argument("--variants", nargs="+", required=True)
    b.add_argument("--desc", default=""); b.add_argument("--keywords", default="")
    b.add_argument("--sep", default="-"); b.add_argument("--org", action="store_true")
    b.add_argument("--no-pcb", action="store_true")

    y = sub.add_parser("sync", help="copy the canonical schematic into every layout variant "
                                     "(LyndLabs convention, not KiCad-native)")
    y.add_argument("--group", required=True); y.add_argument("--item", required=True)
    y.add_argument("--tag", default=""); y.add_argument("--variants", nargs="+", default=None)
    y.add_argument("--source", default=None,
                   help="canonical .kicad_sch (default: block-sources/<lib>/<stem>.kicad_sch)")
    y.add_argument("--sch-version", default=None); y.add_argument("--sch-date", default=None)
    y.add_argument("--sep", default="-")

    if len(sys.argv) == 1:
        menu(); return
    a = ap.parse_args()
    if a.cmd == "symbol":
        create_symbol(a.category, a.item, a.vendor, a.variant, a.org, a.ref,
                      a.datasheet, a.desc, a.smd, a.fp_name, a.sep)
    elif a.cmd == "copy":
        matches = [x for x in all_symbols() if x[0] == a.src and (not a.from_lib or x[1] == a.from_lib)]
        if not matches:
            raise SystemExit(f"source symbol '{a.src}' not found")
        if len(matches) > 1:
            raise SystemExit("ambiguous source; pass --from-lib " + ", ".join(m[1] for m in matches))
        create_symbol(a.category, a.item, a.vendor, a.variant, a.org, a.ref,
                      a.datasheet, a.desc, a.smd, a.fp_name, a.sep,
                      source=matches[0], copy_footprint=a.with_footprint)
    elif a.cmd == "block":
        create_block(a.group, a.item, a.variants, a.vendor, a.tag, a.org,
                     a.desc, a.keywords, a.sep, with_pcb=not a.no_pcb)
    elif a.cmd == "sync":
        sync_block_schematic(a.group, a.item, a.tag, a.source, a.variants,
                             a.sch_version, a.sch_date, a.sep)
    else:
        menu()

if __name__ == "__main__":
    main()
