"""Regenerate the OFL-licensed Japanese subset after changing on-screen text."""

import argparse
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
RENDER = ROOT / "pkg" / "render"
DEFAULT_SOURCE = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")
OUTPUT = RENDER / "assets" / "ParkJP-Bold.otf"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    font = TTFont(args.source, fontNumber=0, recalcTimestamp=False)
    if font["name"].getDebugName(6) != "NotoSansCJKjp-Bold":
        parser.error("Expected Noto Sans CJK JP Bold")
    # Include the in-game labels and the corresponding chapter names.
    files = [
        RENDER / "hud.py",
        RENDER / "gallery.py",
        RENDER / "characters.py",
        ROOT / "pkg" / "engine" / "modes.py",
    ]
    text = "".join(chr(i) for i in range(32, 127)) + "".join(
        path.read_text(encoding="utf-8") for path in files
    )
    options = subset.Options()
    options.name_IDs = ["*"]
    options.layout_features = []
    builder = subset.Subsetter(options)
    builder.populate(text=text)
    builder.subset(font)
    names = {1: "Park JP", 3: "ParkJP-Bold", 4: "Park JP Bold", 6: "ParkJP-Bold", 16: "Park JP"}
    for record in font["name"].names:
        if record.nameID in names:
            record.string = names[record.nameID].encode(record.getEncoding())
    cff = font["CFF "].cff
    cff.fontNames[0] = names[6]
    cff.topDictIndex[0].FamilyName = names[1]
    cff.topDictIndex[0].FullName = names[4]
    font.save(args.output)
    print(f"{args.output} ({len(font.getBestCmap())} characters)")


if __name__ == "__main__":
    main()
