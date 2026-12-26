"""The pictures (bitmaps) inside the game's SWF files, taken out as they are, for the game page.

    python turkce/araclar/swf_resimleri.py liste <swf> [<swf> ...]         # id, kind, width x height of each
    python turkce/araclar/swf_resimleri.py buyukler <klasor> [en_kisa=300]  # the big ones of every SWF under a folder
    python turkce/araclar/swf_resimleri.py cikar <swf> <id> <cikti.png>     # one picture to a PNG

Only the bitmap tags are read (DefineBits, DefineBitsJPEG2/3, DefineBitsLossless/2): the picture is the game's own
and is not changed. The one conversion: a DefineBitsLossless2 (and the alpha of a DefineBitsJPEG3) is stored with
premultiplied alpha; PNG wants straight alpha, so each colour is divided back by its alpha. Needs Pillow.
"""
import io
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from swf import read_swf  # noqa: E402

KINDS = {6: "JPEG", 21: "JPEG2", 35: "JPEG3", 20: "Lossless", 36: "Lossless2"}


def bitmaps(path):
    """{id: (tag code, tag data)} of the bitmap tags of a SWF, and the JPEGTables data (or None)."""
    found, tables = {}, None
    for code, data in read_swf(path)["tags"]:
        if code == 8:
            tables = data
        elif code in KINDS:
            found[struct.unpack_from("<H", data)[0]] = (code, data)
    return found, tables


def _jpeg(data):
    # SWF 8 and earlier JPEGs may start with an erroneous FFD9 FFD8 pair
    return data[4:] if data[:4] == b"\xff\xd9\xff\xd8" else data


def _unpremultiply(image):
    r, g, b, a = image.split()
    px = [(c * 255 // al if al else 0) for c, al in zip(r.getdata(), a.getdata())]
    r.putdata(px)
    g.putdata([(c * 255 // al if al else 0) for c, al in zip(g.getdata(), a.getdata())])
    b.putdata([(c * 255 // al if al else 0) for c, al in zip(b.getdata(), a.getdata())])
    from PIL import Image
    return Image.merge("RGBA", (r, g, b, a))


def picture(code, data, tables=None):
    """The bitmap of a tag as a Pillow image."""
    from PIL import Image
    if code == 6:
        jpeg = _jpeg(data[2:])
        if tables:  # the SWF's shared tables go in front; without them the picture holds its own
            jpeg = _jpeg(tables)[:-2] + jpeg[2:]
        return Image.open(io.BytesIO(jpeg)).convert("RGB")
    if code == 21:
        return Image.open(io.BytesIO(_jpeg(data[2:]))).convert("RGB")
    if code == 35:
        size = struct.unpack_from("<I", data, 2)[0]
        image = Image.open(io.BytesIO(_jpeg(data[6:6 + size]))).convert("RGB")
        alpha = zlib.decompress(data[6 + size:])
        if len(alpha) == image.width * image.height:
            image.putalpha(Image.frombytes("L", image.size, alpha))
        return image
    fmt, width, height = struct.unpack_from("<BHH", data, 2)
    alpha = code == 36
    if fmt == 3:  # colour-mapped: a palette, rows padded to 4 bytes
        n = data[7] + 1
        raw = zlib.decompress(data[8:])
        entry = 4 if alpha else 3
        palette = [raw[i * entry:(i + 1) * entry] for i in range(n)]
        pitch = (width + 3) & ~3
        pixels = raw[n * entry:]
        out = bytearray()
        for y in range(height):
            for x in range(width):
                out += palette[pixels[y * pitch + x]] if pixels[y * pitch + x] < n else bytes(entry)
        image = Image.frombytes("RGBA" if alpha else "RGB", (width, height), bytes(out))
        return _unpremultiply(image) if alpha else image
    raw = zlib.decompress(data[7:])
    if fmt == 5:  # 32-bit: ARGB (Lossless2: premultiplied), or XRGB
        image = Image.frombytes("RGBA", (width, height), raw[:width * height * 4], "raw", "ARGB")
        return _unpremultiply(image) if alpha else image.convert("RGB")
    raise ValueError("bitmap format %d not read" % fmt)


def size_of(code, data, tables=None):
    if code in (20, 36):
        return struct.unpack_from("<HH", data, 3)
    try:
        return picture(code, data, tables).size
    except Exception:
        return (0, 0)


def main(argv):
    if argv[:1] == ["liste"]:
        for path in argv[1:]:
            found, tables = bitmaps(path)
            for bid, (code, data) in sorted(found.items()):
                w, h = size_of(code, data, tables)
                print("%s\t%d\t%s\t%dx%d" % (path, bid, KINDS[code], w, h))
    elif argv[:1] == ["buyukler"]:
        least = int(argv[2]) if len(argv) > 2 else 300
        for folder, _, names in sorted(os.walk(argv[1])):
            for name in sorted(names):
                if not name.lower().endswith(".swf"):
                    continue
                path = os.path.join(folder, name)
                try:
                    found, tables = bitmaps(path)
                except Exception as e:
                    print("%s\tokunamadı: %s" % (path, e))
                    continue
                for bid, (code, data) in sorted(found.items()):
                    w, h = size_of(code, data, tables)
                    if min(w, h) >= least:
                        print("%s\t%d\t%s\t%dx%d" % (path, bid, KINDS[code], w, h))
    elif argv[:1] == ["cikar"] and len(argv) == 4:
        found, tables = bitmaps(argv[1])
        code, data = found[int(argv[2])]
        picture(code, data, tables).save(argv[3])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
