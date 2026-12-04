"""One Llama probe and one assistant generator per app process, loaded in the background at app start so nothing
waits on stage. A lock serialises probe calls (adapter switching is shared state)."""
from __future__ import annotations

import threading

_lock = threading.Lock()
_state = {"probe": None, "error": None, "thread": None, "assistant": False}


def _load_all():
    try:
        p = get_probe()
        from contextlib import closing
        from forgetcheck.db.repo import connect
        from forgetcheck.probe.llama_probe import adapter_for
        with closing(connect()) as con:                 # load the two adapters the demo uses (steps 4 and 5)
            for vid in ("T-v1", "T-v2-exact"):
                ad = adapter_for(con, vid, "B")
                if ad and ad["present"]:
                    with _lock:
                        p._use(ad)
        from forgetcheck.serving.generator import DEFAULT_MODEL, _load
        _load(DEFAULT_MODEL)
        _state["assistant"] = True
    except Exception as e:                       # shown in the sidebar, never hidden
        _state["error"] = f"{type(e).__name__}: {e}"


def preload() -> None:
    if _state["thread"] is None:
        _state["thread"] = threading.Thread(target=_load_all, daemon=True, name="fc-preload")
        _state["thread"].start()


def get_probe():
    with _lock:
        if _state["probe"] is None:
            from forgetcheck.probe.llama_probe import LlamaProbe
            _state["probe"] = LlamaProbe()
        return _state["probe"]


def run(method: str, *args, **kwargs):
    """Call a LlamaProbe method under the lock."""
    p = get_probe()
    with _lock:
        return getattr(p, method)(*args, **kwargs)


def status() -> str:
    if _state["error"]:
        return f"model load failed: {_state['error']}"
    if _state["probe"] is not None and _state["assistant"]:
        return "models ready"
    return "loading models in the background…" if _state["thread"] else "models not loaded"
