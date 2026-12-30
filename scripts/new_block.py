#!/usr/bin/env python3
# Scaffold a single KiCad 10 design block (empty schematic + empty board + metadata).
# Thin wrapper over kicad_lib.make_block; for named variants / menus use lyndlabs_new.py.
#
#   python3 scripts/new_block.py --lib LyndLabs-Displays --name SSD1306-128x64-Front \
#       --part SSD1306 --res 128x64 --variant Front \
#       --desc "SSD1306 128x64 OLED, front-side placement variant." \
#       --keywords "OLED display SSD1306 128x64 front"
#   python3 scripts/new_block.py --lib LyndLabs-Displays --name <Name> --no-pcb
import argparse
import kicad_lib as K

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lib", required=True, help="design block library base (without .kicad_blocks)")
    ap.add_argument("--name", required=True, help='block name (no spaces or / : ; \\ | < > " * ?)')
    ap.add_argument("--part", default=""); ap.add_argument("--res", default="")
    ap.add_argument("--variant", default=""); ap.add_argument("--desc", default="")
    ap.add_argument("--keywords", default=""); ap.add_argument("--no-pcb", action="store_true")
    a = ap.parse_args()
    fields = {"Part": a.part, "Resolution": a.res, "Layout_Variant": a.variant}
    d = K.make_block(a.lib, a.name, fields=fields, description=a.desc,
                     keywords=a.keywords, with_pcb=not a.no_pcb)
    print(d)

if __name__ == "__main__":
    main()
