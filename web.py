import os
from dotenv import load_dotenv
from langchain_community.vectorstores import Chroma
from langchain_community.embeddings import DashScopeEmbeddings
from langchain_community.llms import Tongyi
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from langchain_community.document_loaders import DirectoryLoader, TextLoader
import streamlit as st

# 页面配置
st.set_page_config(page_title="我的学习知识库", layout="wide")
st.title("📚 个人学习笔记 RAG 知识库")

# 加载环境
load_dotenv()
api_key = os.getenv("DASHSCOPE_API_KEY")

# 缓存向量库
@st.cache_resource
def load_rag():
    loader = DirectoryLoader("./docs", glob=["**/*.md", "**/*.txt"], loader_cls=TextLoader, loader_kwargs={"encoding":"utf-8"})
    docs = loader.load()

    splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)
    chunks = splitter.split_documents(docs)

    emb = DashScopeEmbeddings(model="text-embedding-v1", dashscope_api_key=api_key)
    db = Chroma.from_documents(chunks, emb, persist_directory="./chroma_db")
    db.persist()

    prompt = PromptTemplate(
        template="""你是我的学习助手，只根据我提供的笔记回答。
        回答清晰、简洁、不乱编，代码原样输出。

        我的笔记：
        {context}

        问题：{question}
        回答：""",
        input_variables=["context", "question"]
    )

    llm = Tongyi(model_name="qwen-turbo", temperature=0.1, dashscope_api_key=api_key)

    chain = (
        {"context": db.as_retriever(k=3), "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )
    return chain, db

chain, db = load_rag()

# 初始化会话状态
if "question" not in st.session_state:
    st.session_state.question = ""

# 回调函数：回答完自动清空输入框
def clear_input():
    st.session_state.question = st.session_state.widget
    st.session_state.widget = ""

# 输入框绑定回车自动提交 + 自动清空
st.text_input("💬 输入你的问题（回车发送）：", key="widget", on_change=clear_input)

# 如果有问题，就回答
if st.session_state.question:
    with st.spinner("正在检索笔记..."):
        ans = chain.invoke(st.session_state.question)
        st.subheader("📝 回答：")
        st.write(ans)

        st.subheader("🔎 来自你的笔记：")
        sources = db.similarity_search(st.session_state.question, k=3)
        for s in sources:
            st.markdown(f"- `{s.metadata['source']}`")

    # 清空问题
    st.session_state.question = ""
