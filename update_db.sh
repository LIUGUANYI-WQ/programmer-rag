#!/bin/bash
cd ~/programmer-rag
source venv/bin/activate

# 删除旧向量库，强制重建
rm -rf chroma_db
echo "✅ 旧向量库已清除"

# 启动一次加载，自动重建
streamlit run web.py --server.headless true &
sleep 3
pkill -f streamlit

echo "✅ 知识库重建完成！新文档已加入"
