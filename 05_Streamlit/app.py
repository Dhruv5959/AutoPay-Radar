"""Standalone portfolio entry point."""
import streamlit as st
from modules.demo import generate
from modules.main import run

run(st.cache_data(show_spinner=False)(generate))
