"""Reading again, only where it is worth it. Four ways, chosen by the user:
 off       nothing is listened to
 critical  read again only after a serious fault: words missing, repeated or invented, no speech, an end cut off, clipping, an absurd length
 smart     the same, and a doubtful pronunciation is read again too; whatever stays doubtful is left to the user
 max       every part is read several times and the readings are compared
The first reading wins a tie. The recogniser errs itself, so its letter count alone never decides."""
from __future__ import annotations

from . import defects

MODES = {"off": "Унтраалттай", "critical": "Зөвхөн ноцтой алдаа", "smart": "Ухаалаг дахин уншлага", "max": "Хамгийн өндөр чанар"}
EXTRA = (1, 2, 3, 5)
MARGIN = 0.05   # how much clearer a later reading must be when neither has a serious fault


def mode(s: dict) -> str:
    """Settings from before V2.4 have no `quality`: they keep the behaviour they were made with ("old")."""
    q = s.get("quality")
    return q if q in MODES else "old" if s.get("verify") else "off"


def extra(s: dict) -> int:
    n = int(1 if s.get("retakes") is None else s["retakes"])
    return max(0, min(5, n))


def penalty(r: dict) -> float:
    """Lower is better. A serious fault outweighs any difference in letters."""
    f = r.get("flags") or []
    return sum(x in defects.SERIOUS for x in f) + 0.04 * sum(x not in defects.SERIOUS and x not in ("doubt", "not_heard") for x in f) + (r.get("score") or 0)


def again(how: str, r: dict) -> bool:
    if how == "max":
        return True
    f = r.get("flags") or []
    return defects.serious(f) or how == "smart" and "doubt" in f


def best(rs: list[dict]) -> int:
    """Index of the reading to use."""
    k = 0
    for i, r in enumerate(rs[1:], 1):
        a, b = rs[k], r
        if penalty(b) < penalty(a) - (0 if defects.serious(a.get("flags") or []) else MARGIN):
            k = i
    return k


def change(k: int, r: dict | None, s: dict) -> dict:
    """What the k-th extra reading does differently besides its seed. Only controls the engine really has."""
    if not k or not r:
        return {}
    f, out = r.get("flags") or [], {}
    if "cut_end" in f or "missing" in f or "length" in f and (r.get("numbers") or {}).get("syllables_per_s", 0) > 6:
        out["speed"] = 0.93          # more room for all the words
    if k >= 2 and {"missing", "repeated", "invented"} & set(f):
        out["guidance_scale"] = min(4.0, float(s.get("guidance_scale") or 2.0) + 0.5)  # keeps closer to the text
    return out
