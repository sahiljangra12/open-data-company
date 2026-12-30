"""Packs the trained matcher into one small file a browser can read (docs/assets/matcher/model.bin, about 16 MB instead of 91).

  word table   4 bits a number, one scale for every 32 numbers; tokens no English question can produce are left out
  layers       8 bits a number, one scale a row
  the rest     32-bit numbers, as trained (biases, layer norms, positions)

Get the trained model from the matcher-latest release, unpack it, then:  python model/pack.py path/to/sustainability-matcher
docs/assets/matcher.js reads the file. After packing, run  node scripts/build_matcher_index.mjs --all  and  node tests/check_matcher.mjs
"""
import json
import pathlib
import re
import struct
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = pathlib.Path(sys.argv[1])
OUT = ROOT / "docs" / "assets" / "matcher"
POSITIONS = 64


def main():
    raw = (SRC / "model.safetensors").read_bytes()
    n = struct.unpack("<Q", raw[:8])[0]
    head = json.loads(raw[8:8 + n])
    W = {k: np.frombuffer(raw, np.float32, count=int(np.prod(v["shape"])), offset=8 + n + v["data_offsets"][0]).reshape(v["shape"])
         for k, v in head.items() if k != "__metadata__" and v["dtype"] == "F32" and not k.startswith("pooler")}
    vocab = json.loads((SRC / "tokenizer.json").read_text())["model"]["vocab"]
    keep = [t for t, _ in sorted(vocab.items(), key=lambda x: x[1]) if t in ("[UNK]", "[CLS]", "[SEP]") or re.fullmatch(r"(##)?[a-z0-9]+|(##)?[^\w\s]|(##)?[₀-₉²³°µ]", t)]
    parts, table, at = [], {}, 0

    def put(name, kind, shape, *arrays):
        nonlocal at
        spots = []
        for a in arrays:
            b = a.tobytes()
            b += b"\0" * (-len(b) % 4)
            spots.append(at)
            parts.append(b)
            at += len(b)
        table[name] = {"kind": kind, "shape": list(shape), "at": spots}

    for k, w in W.items():
        name = k.replace("encoder.layer.", "l").replace("embeddings.", "e.", 1)
        if k == "embeddings.word_embeddings.weight":
            x = w[[vocab[t] for t in keep]]
            b = x.reshape(-1, 32)
            top = b[np.arange(len(b)), np.abs(b).argmax(1)]
            scale = np.where(top == 0, 1, top / -8).astype(np.float32)
            q = (np.clip(np.round(b / scale[:, None]), -8, 7) + 8).astype(np.uint8).reshape(-1)
            put(name, "q4", x.shape, q[::2] | (q[1::2] << 4), scale)
        elif k == "embeddings.position_embeddings.weight":
            put(name, "f32", (POSITIONS, w.shape[1]), w[:POSITIONS])
        elif w.ndim == 2 and "layer." in k:
            scale = (np.abs(w).max(1) / 127).astype(np.float32)
            put(name, "q8", w.shape, np.round(w / scale[:, None]).astype(np.int8), scale)
        else:
            put(name, "f32", w.shape, w)
    header = json.dumps({"vocab": keep, "tensors": table}, separators=(",", ":"), ensure_ascii=False).encode()
    header += b" " * (-(len(header) + 4) % 4)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "model.bin").write_bytes(struct.pack("<I", len(header)) + header + b"".join(parts))
    print(len(keep), "tokens,", round((OUT / "model.bin").stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
