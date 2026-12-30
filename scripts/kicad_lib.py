#!/usr/bin/env python3
"""Shared KiCad 10 templates + file helpers for the LyndLabs library scripts.

Format versions (what KiCad 10 writes, verified with kicad-cli):
    kicad_sym 20251024   kicad_sch 20260306   kicad_pcb 20260206   generator_version 10.0
"""
import os, re, uuid, json, glob, datetime

SYM_VER = "20251024"
SCH_VER = "20260306"
PCB_VER = "20260206"
GEN_VER = "10.0"
BLOCK_VERSION = "0.1.0"

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = "${LYNDLABS_KICAD_LIB}"
P = lambda *a: os.path.join(REPO, *a)

# ---------------------------------------------------------------- naming
INVALID = set('/:;\\|<>"*?')

def clean(token):
    """Trim and reject characters KiCad forbids in library item names."""
    t = (token or "").strip().replace(" ", "_")
    bad = sorted(set(t) & INVALID)
    if bad:
        raise ValueError(f"'{token}' contains characters not allowed in a KiCad name: {''.join(bad)}")
    return t

def build_name(vendor="", item="", variant="", org="", tag="", sep="_"):
    """Assemble org<sep>vendor<sep>item<sep>tag<sep>variant, skipping empty parts."""
    parts = [clean(p) for p in (org, vendor, item, tag, variant) if p and p.strip()]
    if not parts:
        raise ValueError("name is empty")
    return sep.join(parts)

# ---------------------------------------------------------------- symbols
def empty_symbol_lib():
    return (f'(kicad_symbol_lib\n\t(version {SYM_VER})\n\t(generator "kicad_symbol_editor")\n'
            f'\t(generator_version "{GEN_VER}")\n)\n')

def symbol_block(name, ref="U", value=None, footprint="", datasheet="", descr=""):
    """A minimal, valid one-tab-indented (symbol ...) block: body rectangle, no pins."""
    value = name if value is None else value
    def prop(k, v, y, hide=False):
        h = "\n\t\t\t(hide yes)" if hide else ""
        return (f'\t\t(property "{k}" "{v}"\n\t\t\t(at 0 {y} 0)\n\t\t\t(show_name no)\n'
                f'\t\t\t(do_not_autoplace no){h}\n\t\t\t(effects\n\t\t\t\t(font\n'
                f'\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)')
    return "\n".join([
        f'\t(symbol "{name}"',
        '\t\t(exclude_from_sim no)', '\t\t(in_bom yes)', '\t\t(on_board yes)',
        prop("Reference", ref, 5.08),
        prop("Value", value, 0),
        prop("Footprint", footprint, -5.08, hide=True),
        prop("Datasheet", datasheet, 0, hide=True),
        prop("Description", descr, 0, hide=True),
        f'\t\t(symbol "{name}_0_1"',
        '\t\t\t(rectangle',
        '\t\t\t\t(start -5.08 5.08)', '\t\t\t\t(end 5.08 -5.08)',
        '\t\t\t\t(stroke\n\t\t\t\t\t(width 0.254)\n\t\t\t\t\t(type default)\n\t\t\t\t)',
        '\t\t\t\t(fill\n\t\t\t\t\t(type background)\n\t\t\t\t)',
        '\t\t\t)',
        '\t\t)',
        '\t)',
    ]) + "\n"

def list_symbols(lib_path):
    if not os.path.exists(lib_path):
        return []
    txt = open(lib_path).read()
    return re.findall(r'\n\t\(symbol "([^"]+)"', txt)

def extract_symbol_block(lib_path, name):
    """Return the full one-tab-indented (symbol "name" ...) block by paren matching."""
    txt = open(lib_path).read()
    m = re.search(r'\n\t\(symbol "' + re.escape(name) + r'"', txt)
    if not m:
        return None
    i = m.start() + 1
    depth = 0
    for j in range(i, len(txt)):
        if txt[j] == '(':
            depth += 1
        elif txt[j] == ')':
            depth -= 1
            if depth == 0:
                return txt[i:j + 1] + "\n"
    return None

def rename_symbol_block(block, old, new, new_value=None):
    """Rename a copied symbol block (header + _0_1 unit names + Value)."""
    out = block.replace(f'"{old}', f'"{new}')  # covers (symbol "old" and (symbol "old_0_1"
    if new_value is not None:
        out = re.sub(r'(\(property "Value" ")[^"]*(")', r'\g<1>' + new_value + r'\2', out, count=1)
    return out

def set_block_footprint(block, footprint):
    return re.sub(r'(\(property "Footprint" ")[^"]*(")', r'\g<1>' + footprint + r'\2', block, count=1)

def insert_symbol(lib_path, block):
    """Create lib if needed and insert a symbol block before the final ')'."""
    if not os.path.exists(lib_path):
        os.makedirs(os.path.dirname(lib_path), exist_ok=True)
        open(lib_path, "w").write(empty_symbol_lib())
    txt = open(lib_path).read()
    i = txt.rstrip().rfind(')')
    open(lib_path, "w").write(txt[:i] + block + txt[i:])

def symbol_exists(lib_path, name):
    return name in list_symbols(lib_path)

# ---------------------------------------------------------------- footprints
def footprint_file(name, descr="", model_path="", smd=False):
    attr = "smd" if smd else "through_hole"
    body = model_block = ""
    if model_path:
        model_block = (f'\t(model "{model_path}"\n\t\t(offset (xyz 0 0 0))\n'
                       f'\t\t(scale (xyz 1 1 1))\n\t\t(rotate (xyz 0 0 0))\n\t)\n')
    return (
        f'(footprint "{name}"\n\t(version {PCB_VER})\n\t(generator "pcbnew")\n'
        f'\t(generator_version "{GEN_VER}")\n\t(layer "F.Cu")\n\t(descr "{descr}")\n'
        f'\t(attr {attr})\n'
        f'\t(property "Reference" "REF**"\n\t\t(at 0 -3 0)\n\t\t(layer "F.SilkS")\n'
        f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n\t\t\t\t(thickness 0.15)\n\t\t\t)\n\t\t)\n\t)\n'
        f'\t(property "Value" "{name}"\n\t\t(at 0 3 0)\n\t\t(layer "F.Fab")\n'
        f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n\t\t\t\t(thickness 0.15)\n\t\t\t)\n\t\t)\n\t)\n'
        f'\t(fp_rect\n\t\t(start -2 -2)\n\t\t(end 2 2)\n\t\t(stroke\n\t\t\t(width 0.05)\n'
        f'\t\t\t(type default)\n\t\t)\n\t\t(fill no)\n\t\t(layer "F.CrtYd")\n\t)\n'
        f'{model_block}'
        f')\n'
    )

# ---------------------------------------------------------------- 3D model placeholder
STEP_PLACEHOLDER = (
    "ISO-10303-21;\n/* LyndLabs placeholder STEP model. Replace with the real part geometry. */\n"
    "ENDSEC;\nEND-ISO-10303-21;\n"
)
def write_step_placeholder(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        open(path, "w").write(STEP_PLACEHOLDER)
        return True
    return False

def model_uri(category_lib, filename):
    return f"{ENV}/3dmodels/{category_lib}.3dshapes/{filename}"

# ---------------------------------------------------------------- design blocks
_LAYER_LINES = [
 '(0 "F.Cu" signal "top_layer")', '(2 "B.Cu" signal "bottom_layer")',
 '(9 "F.Adhes" user "F.Adhesive")', '(11 "B.Adhes" user "B.Adhesive")',
 '(13 "F.Paste" user)', '(15 "B.Paste" user)',
 '(5 "F.SilkS" user "F.Silkscreen")', '(7 "B.SilkS" user "B.Silkscreen")',
 '(1 "F.Mask" user)', '(3 "B.Mask" user)',
 '(17 "Dwgs.User" user "User.Drawings")', '(19 "Cmts.User" user "User.Comments")',
 '(21 "Eco1.User" user "User.Eco1")', '(23 "Eco2.User" user "User.Eco2")',
 '(25 "Edge.Cuts" user)', '(27 "Margin" user)',
 '(31 "F.CrtYd" user "F.Courtyard")', '(29 "B.CrtYd" user "B.Courtyard")',
 '(35 "F.Fab" user)', '(33 "B.Fab" user)',
]
def empty_sch():
    return (f'(kicad_sch\n\t(version {SCH_VER})\n\t(generator "eeschema")\n'
            f'\t(generator_version "{GEN_VER}")\n\t(uuid "{uuid.uuid4()}")\n'
            f'\t(paper "A4")\n\t(lib_symbols)\n\t(symbol_instances)\n\t(embedded_fonts no)\n)\n')

def empty_pcb():
    layers = "\n".join("\t\t" + l for l in _LAYER_LINES)
    return (f'(kicad_pcb\n\t(version {PCB_VER})\n\t(generator "pcbnew")\n'
            f'\t(generator_version "{GEN_VER}")\n\t(general\n\t\t(thickness 1.6)\n'
            f'\t\t(legacy_teardrops no)\n\t)\n\t(paper "A4")\n\t(layers\n{layers}\n\t)\n'
            f'\t(setup\n\t\t(pad_to_mask_clearance 0)\n\t)\n\t(net 0 "")\n)\n')

def make_block(group_lib, name, fields=None, description="", keywords="", with_pcb=True):
    d = P("blocks", group_lib + ".kicad_blocks", name + ".kicad_block")
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, name + ".kicad_sch"), "w").write(empty_sch())
    if with_pcb:
        open(os.path.join(d, name + ".kicad_pcb"), "w").write(empty_pcb())
    f = {"Sch_Version": "0.0.0", "Layout_Version": BLOCK_VERSION, "Status": "empty-scaffold",
         "Sch_Format": SCH_VER, "Pcb_Format": PCB_VER, "KiCad_Target": GEN_VER}
    if fields:
        f = {**fields, **f}
    meta = {"description": description, "keywords": keywords, "fields": f}
    open(os.path.join(d, name + ".json"), "w").write(json.dumps(meta, indent=0))
    return d

# --------------------------------------- shared-schematic sync (NON-KiCad-native)
# KiCad binds one schematic + <=1 layout per .kicad_block. To get "one schematic,
# many layouts" we keep a canonical schematic under block-sources/ and copy it into
# each variant block. This is a LyndLabs convention, NOT a KiCad feature.
SRC_ROOT = "block-sources"

def block_lib_dir(group_lib):
    return P("blocks", group_lib + ".kicad_blocks")

def source_sch_path(group_lib, stem):
    return P(SRC_ROOT, group_lib, stem + ".kicad_sch")

def stable_uuid(key):
    """Deterministic per-key UUID so re-syncs don't churn and variants never collide."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "lyndlabs:" + key))

def set_root_uuid(sch_text, new_uuid):
    """Replace only the first (uuid "...") — the schematic's root sheet UUID."""
    return re.sub(r'(\(uuid ")[0-9a-fA-F-]+(")', r'\g<1>' + new_uuid + r'\2', sch_text, count=1)

def block_is_locked(block_dir):
    """True if KiCad appears to have the block open (any .lck present)."""
    return bool(glob.glob(os.path.join(block_dir, "*.lck")) +
                glob.glob(os.path.join(block_dir, "~*.lck")))

def find_variant_blocks(group_lib, stem, sep="-", only=None):
    """[(block_name, variant, block_dir)] for <stem><sep><variant>.kicad_block folders."""
    lib_dir = block_lib_dir(group_lib)
    out = []
    if os.path.isdir(lib_dir):
        for d in sorted(os.listdir(lib_dir)):
            if not d.endswith(".kicad_block"):
                continue
            bname = d[:-len(".kicad_block")]
            if not bname.startswith(stem + sep):
                continue
            variant = bname[len(stem) + len(sep):]
            if only and variant not in only:
                continue
            out.append((bname, variant, os.path.join(lib_dir, d)))
    return out

def stamp_schematic_fields(json_path, sch_version=None, sch_date=None):
    """Update a block's .json: Sch_Version/Sch_Date, migrate Block_Version->Layout_Version,
    and advance an empty-scaffold Status. Records that the schematic is script-synced."""
    if not os.path.exists(json_path):
        return
    meta = json.load(open(json_path))
    f = meta.get("fields", {})
    if "Block_Version" in f and "Layout_Version" not in f:
        f["Layout_Version"] = f.pop("Block_Version")
    if sch_version:
        f["Sch_Version"] = sch_version
    f["Sch_Date"] = sch_date or datetime.date.today().isoformat()
    f["Sch_Source"] = "script-synced"  # NON-KiCad-native: not hand-edited in the variant
    if not f.get("Status") or "empty-scaffold" in f.get("Status", ""):
        f["Status"] = "schematic-synced; layout-pending"
    meta["fields"] = f
    open(json_path, "w").write(json.dumps(meta, indent=0))

# ---------------------------------------------------------------- lib tables
_TABLES = {
 "fp":  ("fp-lib-table",           "fp_lib_table",           "footprints/{n}.pretty"),
 "sym": ("sym-lib-table",          "sym_lib_table",          "symbols/{n}.kicad_sym"),
 "blk": ("design-block-lib-table", "design_block_lib_table", "blocks/{n}.kicad_blocks"),
}
def upsert_lib_table(kind, nickname, descr=""):
    fname, tag, uri_tmpl = _TABLES[kind]
    path = P(fname)
    if not os.path.exists(path):
        open(path, "w").write(f'({tag}\n\t(version 7)\n)\n')
    txt = open(path).read()
    if re.search(r'\(name "' + re.escape(nickname) + r'"\)', txt):
        return False
    uri = ENV + "/" + uri_tmpl.format(n=nickname)
    row = f'\t(lib (name "{nickname}") (type "KiCad") (uri "{uri}") (options "") (descr "{descr}"))\n'
    i = txt.rstrip().rfind(')')
    open(path, "w").write(txt[:i] + row + txt[i:])
    return True
