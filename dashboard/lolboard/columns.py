"""`st.dataframe` column configs shared by the pages."""

import streamlit as st

NUM = st.column_config.NumberColumn


def PCT(label: str | None = None) -> st.column_config.NumberColumn:  # noqa: N802 - used like a config constant
    return NUM(label, format="%.0f%%")


def icon(label: str = "") -> st.column_config.ImageColumn:
    return st.column_config.ImageColumn(label, width="small")


DATETIME = st.column_config.DatetimeColumn(format="DD/MM/YYYY HH:mm")
