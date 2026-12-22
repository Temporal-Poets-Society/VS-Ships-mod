"""A ship's data files. One may say `"like": "../<other ship>"` and give only what differs: objects are merged key by key, null
takes a key away, anything else replaces."""
import json
import os


def load(folder, name):
    """`name`.json of a ship's folder, over the ship it is like."""
    with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
        P = json.load(f)
    like = P.pop("like", None)
    return _over(load(os.path.join(folder, like), name), P) if like else P


def _over(base, P):
    out = dict(base)
    for k, v in P.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = _over(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out
