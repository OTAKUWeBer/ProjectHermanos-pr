import argparse
import gzip
import lzma
import struct
import sys
import time
import zipfile
from pathlib import Path

DES_KEY = b".on%^A.o"
DES_IV = b"Th1s1sSp"


def log(msg: str) -> None:
    print(msg, flush=True)


def lz4_decompress_raw(src: bytes, out_len: int) -> bytes:
    out = bytearray()
    i, n = 0, len(src)
    while i < n:
        tok = src[i]
        i += 1
        lit = tok >> 4
        if lit == 15:
            while i < n:
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        out.extend(src[i : i + lit])
        i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        mlen = (tok & 0x0F) + 4
        if (tok & 0x0F) == 15:
            while i < n:
                b = src[i]
                i += 1
                mlen += b
                if b != 255:
                    break
        start = len(out) - off
        for k in range(mlen):
            out.append(out[start + k])
    return bytes(out[:out_len])


def decompress_blob(blob: bytes) -> bytes | None:
    if len(blob) >= 2 and blob[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(blob)
        except Exception:
            return None
    if len(blob) >= 9 and blob[0] == 0x5D:
        props = blob[0]
        lc = props % 9
        rem = props // 9
        lp = rem % 5
        pb = rem // 5
        dict_size = int.from_bytes(blob[1:5], "little")
        expected = int.from_bytes(blob[5:9], "little")
        try:
            dec = lzma.LZMADecompressor(
                format=lzma.FORMAT_RAW,
                filters=[{"id": lzma.FILTER_LZMA1, "dict_size": dict_size, "lc": lc, "lp": lp, "pb": pb}],
            )
            data = dec.decompress(blob[9:])
            if len(data) >= expected:
                return data[:expected]
        except Exception:
            return None
    return None


def is_plausible_text(data: bytes) -> bool:
    if not data or b"\x00" in data[:512]:
        return False
    try:
        data[:1024].decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def decrypt_res_blob(data: bytes, require_text: bool = False) -> bytes | None:
    if len(data) < 8:
        return None
    try:
        from Crypto.Cipher import DES
    except ImportError:
        return None
    plain_len, cipher_len = struct.unpack_from("<II", data)
    if cipher_len == 0 or cipher_len % DES.block_size or cipher_len > len(data) - 8:
        return None
    plaintext = DES.new(DES_KEY, DES.MODE_CBC, DES_IV).decrypt(data[8 : 8 + cipher_len])
    if plain_len == 0 or plain_len > len(plaintext):
        return None
    out = plaintext[:plain_len]
    if require_text and not is_plausible_text(out):
        return None
    return out


def extract_serialized_textassets(cab: bytes) -> list[tuple[str, bytes]]:
    if len(cab) < 28:
        return []
    msize, fsize, ver, doff, endian = struct.unpack_from(">IIIIB", cab, 0)
    if ver < 9 or ver > 25 or fsize != len(cab) or doff >= len(cab) or msize >= len(cab):
        return []
    ep = "<" if endian == 0 else ">"
    mp = 20
    uv_end = cab.find(b"\x00", mp)
    if uv_end < 0 or uv_end > 48:
        return []
    mp = uv_end + 1 + 4
    if mp + 5 > len(cab):
        return []
    has_tt = cab[mp]
    mp += 1
    tc = struct.unpack_from(ep + "I", cab, mp)[0]
    mp += 4
    if tc > 10000:
        return []
    types = []
    for _ in range(tc):
        if mp + 7 > len(cab):
            return []
        cid = struct.unpack_from(ep + "i", cab, mp)[0]
        mp += 4 + 1 + 2
        mp += 32 if (cid < 0 or cid == 114) else 16
        if has_tt:
            if mp + 8 > len(cab):
                return []
            nn, sb = struct.unpack_from(ep + "II", cab, mp)
            mp += 8 + nn * 24 + sb
        types.append(cid)
    if 49 not in types or mp + 4 > len(cab):
        return []
    oc = struct.unpack_from(ep + "I", cab, mp)[0]
    mp += 4
    if oc > 200000:
        return []
    results = []
    for _ in range(oc):
        mp = (mp + 3) & ~3
        if mp + 20 > len(cab):
            break
        mp += 8
        bstart, bsize, tid = struct.unpack_from(ep + "III", cab, mp)
        mp += 12
        if tid < len(types) and types[tid] == 49:
            obj = cab[doff + bstart : doff + bstart + bsize]
            if len(obj) < 8:
                continue
            nlen = struct.unpack_from(ep + "I", obj, 0)[0]
            if 4 + nlen + 4 > len(obj):
                continue
            name = obj[4 : 4 + nlen].decode("utf-8", "ignore")
            op = (4 + nlen + 3) & ~3
            if op + 4 > len(obj):
                continue
            slen = struct.unpack_from(ep + "I", obj, op)[0]
            raw = obj[op + 4 : op + 4 + slen]
            results.append((name, raw))
    return results


def extract_unityfs_textassets(bundle: bytes) -> list[tuple[str, bytes]]:
    if bundle[:7] != b"UnityFS":
        return []
    try:
        pos = 12
        for _ in range(2):
            pos = bundle.index(0, pos) + 1
        size, csize, usize, flags = struct.unpack_from(">QIII", bundle, pos)
        pos += 20
        bi_raw = bundle[pos : pos + csize] if (flags & 0x80) == 0 else bundle[len(bundle) - csize :]
        comp_type = flags & 0x3F
        if comp_type in (2, 3):
            bi = lz4_decompress_raw(bi_raw, usize)
        elif comp_type == 1:
            bi = lzma.decompress(bi_raw)
        else:
            bi = bi_raw
        if (flags & 0x80) == 0:
            pos += csize
        p = 16
        nb = struct.unpack_from(">I", bi, p)[0]
        p += 4
        blocks_out = bytearray()
        for _ in range(nb):
            bu, bc, bf = struct.unpack_from(">IIH", bi, p)
            p += 10
            chunk = bundle[pos : pos + bc]
            pos += bc
            bcomp = bf & 0x3F
            if bcomp in (2, 3):
                blocks_out.extend(lz4_decompress_raw(chunk, bu))
            elif bcomp == 1:
                blocks_out.extend(lzma.decompress(chunk))
            else:
                blocks_out.extend(chunk)
        nn = struct.unpack_from(">I", bi, p)[0]
        p += 4
        results = []
        data_buf = bytes(blocks_out)
        for _ in range(nn):
            noff, nsz, _ = struct.unpack_from(">QQI", bi, p)
            p += 20
            e = bi.index(0, p)
            p = e + 1
            node_data = data_buf[noff : noff + nsz]
            results.extend(extract_serialized_textassets(node_data))
        return results
    except Exception:
        return []


def output_ext_for(name: str, plain: bytes) -> str:
    lower = name.lower()
    if lower.endswith((".csv", ".json", ".txt", ".xml")):
        return ""
    sample = plain[:256]
    if b"," in sample and (b"\n" in sample or b"\r" in sample):
        return ".csv"
    return ".txt"


def process_input(src_path: Path, out_root: Path) -> dict[str, int]:
    t0 = time.time()
    raw_dir = out_root / "raw"
    dec_dir = out_root / "decompressed"
    cfg_dir = out_root / "decrypted"
    raw_dir.mkdir(parents=True, exist_ok=True)
    dec_dir.mkdir(parents=True, exist_ok=True)
    cfg_dir.mkdir(parents=True, exist_ok=True)

    counts = {"extracted": 0, "decompressed": 0, "decrypted": 0}

    try:
        from Crypto.Cipher import DES as _DES_CHECK
        has_des = _DES_CHECK is not None
    except ImportError:
        has_des = False

    log(f"[INIT] DES decryptor: {'OK' if has_des else 'MISSING (install pycryptodome)'}")

    if src_path.is_file() and zipfile.is_zipfile(src_path):
        log(f"[1/2] Extracting archive: {src_path.name}")
        with zipfile.ZipFile(src_path, "r") as zf:
            members = [info for info in zf.infolist() if not info.is_dir()]
            total_members = len(members)
            log(f"[1/2] Found {total_members} files inside archive")
            for idx, info in enumerate(members, 1):
                target = raw_dir / info.filename
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(info.filename))
                counts["extracted"] += 1
                if idx % 500 == 0 or idx == total_members:
                    log(f"[1/2] Extracted {idx}/{total_members} files...")
        scan_root = raw_dir
    elif src_path.is_dir():
        log(f"[1/2] Using extracted directory: {src_path}")
        scan_root = src_path
    else:
        raise ValueError(f"Unsupported input: {src_path}")

    files = [p for p in sorted(scan_root.rglob("*")) if p.is_file()]
    total_files = len(files)
    log(f"[2/2] Scanning {total_files} files for compression & encryption...")

    for idx, p in enumerate(files, 1):
        rel = p.relative_to(scan_root)
        blob = p.read_bytes()
        unpacked = decompress_blob(blob)
        work_blob = unpacked if unpacked is not None else blob
        if unpacked is not None:
            dest = dec_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(unpacked)
            counts["decompressed"] += 1
            log(f"[DECOMPRESS] {rel} ({len(blob)} -> {len(unpacked)} bytes)")

        plain = decrypt_res_blob(work_blob, require_text=True) if has_des else None
        if plain is not None:
            ext = output_ext_for(p.name, plain)
            dest = cfg_dir / f"{rel}{ext}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(plain)
            counts["decrypted"] += 1
            log(f"[DECRYPT] {rel} -> decrypted/{rel}{ext} ({len(plain)} bytes)")
        elif has_des:
            text_assets = (
                extract_unityfs_textassets(work_blob)
                if work_blob[:7] == b"UnityFS"
                else extract_serialized_textassets(work_blob)
            )
            for name, raw_ta in text_assets:
                dec_ta = decrypt_res_blob(raw_ta)
                if dec_ta is not None:
                    ext = output_ext_for(name, dec_ta)
                    out_ta = cfg_dir / rel.parent / f"{name}{ext}"
                    out_ta.parent.mkdir(parents=True, exist_ok=True)
                    out_ta.write_bytes(dec_ta)
                    counts["decrypted"] += 1
                    log(f"[DECRYPT] {rel}::{name} -> {name}{ext} ({len(dec_ta)} bytes)")

        if idx % 500 == 0 or idx == total_files:
            elapsed = time.time() - t0
            log(
                f"[2/2] Progress {idx}/{total_files} | "
                f"decompressed={counts['decompressed']} decrypted={counts['decrypted']} ({elapsed:.1f}s)"
            )

    return counts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    raw_in = args.input or input("Enter OBB / APK file or extracted folder path: ")
    src_path = Path(raw_in.strip().strip('"').strip("'")).expanduser().resolve()
    if not src_path.exists():
        log(f"Input not found: {src_path}")
        return 1

    out_path = (
        Path(args.out).expanduser().resolve()
        if args.out
        else (Path(__file__).resolve().parent / f"{src_path.stem}_decrypted")
    )
    log(f"[*] Processing {src_path} -> {out_path}")
    counts = process_input(src_path, out_path)
    log(
        f"[DONE] extracted={counts['extracted']} "
        f"decompressed={counts['decompressed']} "
        f"decrypted={counts['decrypted']} -> {out_path}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
