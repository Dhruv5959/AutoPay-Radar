"""Standalone portfolio entry point."""
import streamlit as st
from radar.demo import generate
from radar.main import run

run(st.cache_data(show_spinner=False)(generate))
