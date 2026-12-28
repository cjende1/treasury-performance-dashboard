"""Thin Streamlit SIDEBAR component: 'Copy latest blotter to archive'.

The work agent calls render_blotter_sync_button() from inside the app's sidebar
(e.g. 'with st.sidebar:' or directly, since the component uses st.sidebar itself).
It must NOT be placed on the locked landing page, and it makes no change to any approved
HTML template. Logic lives in common/blotter_sync.py.
"""

from __future__ import annotations

from typing import Any, Optional

from common.blotter_sync import load_blotter_sync_config, sync_latest_blotter

_RESULT_KEY = "_blotter_sync_last_result"
_PENDING_KEY = "_blotter_sync_pending"


def _show(sb: Any, res: dict) -> None:
    status = res.get("status")
    if status == "copied":
        sb.success(res.get("message", "Copied."))
    elif status in ("error", "no_match"):
        sb.error(res.get("message", "Blotter copy failed."))
    else:
        sb.info(res.get("message", ""))
    if res.get("source"):
        sb.caption(f"Source: {res['source']}  \nModified: {res.get('source_mtime')}")
    if res.get("destination"):
        sb.caption(f"Destination: {res['destination']}  \nOverwrote existing file: "
                   f"{'yes' if res.get('overwritten') else 'no'}")
    if res.get("backup"):
        sb.caption(f"Backup: {res['backup']}")


def _finish(st: Any, res: dict) -> None:
    st.session_state[_RESULT_KEY] = res
    st.session_state.pop(_PENDING_KEY, None)
    if res.get("status") == "copied":
        st.cache_data.clear()
        st.rerun()


def render_blotter_sync_button(config: Optional[Any] = None, onedrive_root: Optional[Any] = None) -> Optional[dict]:
    """Render the button in st.sidebar. Returns the last result dict, if any."""
    import streamlit as st

    cfg = load_blotter_sync_config(config)
    if not cfg.get("enabled", True):
        return None
    sb = st.sidebar
    sb.markdown("**Trading blotter**")
    if sb.button(cfg.get("button_label", "Copy latest blotter to archive"), key="blotter_sync_button"):
        res = sync_latest_blotter(config, onedrive_root=onedrive_root)
        if res.get("status") == "needs_confirmation":
            st.session_state[_PENDING_KEY] = res
        else:
            _finish(st, res)

    pending = st.session_state.get(_PENDING_KEY)
    if pending:
        sb.warning(pending.get("message"))
        sb.caption(f"Source: {pending.get('source')}  \nModified: {pending.get('source_mtime')}")
        ok = sb.checkbox("Overwrite the archive copy (a backup is saved in _backup first)",
                         key="blotter_sync_confirm_overwrite")
        c1, c2 = sb.columns(2)
        if c1.button("Confirm overwrite", key="blotter_sync_confirm", disabled=not ok):
            _finish(st, sync_latest_blotter(config, confirm_overwrite=True, onedrive_root=onedrive_root))
        if c2.button("Cancel", key="blotter_sync_cancel"):
            st.session_state.pop(_PENDING_KEY, None)
            st.rerun()

    last = st.session_state.get(_RESULT_KEY)
    if last:
        _show(sb, last)
    return last
