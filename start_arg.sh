#!/bin/bash


# 进入项目目录

cd ~/programmer-rag || exit

source venv/bin/activate

streamlit run web.py --server.headless true
