"""Native Streamlit presentation helpers for the approval UI."""

import streamlit as st


def show_flash(flash: tuple[str, str] | None) -> None:
    """Show a friendly status message instead of raw data."""
    if not flash:
        return
    kind, message = flash
    if kind == "error":
        st.error(message)
    else:
        st.success(message)


def hero(title: str, subtitle: str, badge: str, tone: str = "good") -> None:
    """Render the page header using only native theme styling."""
    st.title(title)
    st.caption(subtitle)
    st.markdown(f"**Status: {badge}**")


def card(title: str, markdown: str) -> None:
    """Render one bordered content card using native theme styling."""
    with st.container(border=True):
        st.subheader(title)
        st.markdown(markdown)


def flash(kind: str, message: str) -> None:
    """Store a friendly message for the next Streamlit rerun."""
    st.session_state["flash"] = (kind, message)
    st.rerun()


def body(markdown: str) -> str:
    """Remove a section heading; the UI renders its own title."""
    return "\n".join(markdown.splitlines()[1:]).strip()
