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

# 加载配置
load_dotenv()
api_key = os.getenv("DASHSCOPE_API_KEY")
emb_model = os.getenv("EMBEDDING_MODEL")
llm_model = os.getenv("LLM_MODEL")
temp = float(os.getenv("LLM_TEMPERATURE"))

# 加载笔记
def load_all_notes():
    loader = DirectoryLoader(
        path="./docs",
        glob=["**/*.md", "**/*.txt"],
        loader_cls=TextLoader,
        loader_kwargs={"encoding": "utf-8"}
    )
    docs = loader.load()
    print(f"✅ 加载完成，共 {len(docs)} 个笔记文件")
    return docs

# 技术文本分割
def split_docs(docs):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=100,
        separators=[
            "\n```",
            "\n## ",
            "\n### ",
            "\n\n",
            "\n",
            " ",
            ""
        ]
    )
    chunks = splitter.split_documents(docs)
    print(f"✅ 切分完成，共 {len(chunks)} 个片段")
    return chunks

# 构建向量库
def build_vector_db(chunks):
    emb = DashScopeEmbeddings(
        model=emb_model,
        dashscope_api_key=api_key
    )
    db = Chroma.from_documents(
        documents=chunks,
        embedding=emb,
        persist_directory="./chroma_db"
    )
    db.persist()
    print("✅ 向量库初始化完成")
    return db

# 构建RAG链（核心修复：用官方新版接口）
def build_rag_chain(db):
    # 检索器
    retriever = db.as_retriever(search_kwargs={"k": 3})
    
    # 技术专属提示词
    prompt = PromptTemplate(
        input_variables=["context", "question"],
        template="""你是专业程序员学习助手，基于提供的技术笔记回答问题。
        要求：
        1. 仅使用参考内容作答，不编造
        2. 涉及代码需保留语法格式，不修改逻辑
        3. 知识点条理清晰，优先回答核心问题
        
        参考内容：
        {context}
        
        用户问题：
        {question}
        
        回答："""
    )
    
    # 初始化大模型
    llm = Tongyi(
        model_name=llm_model,
        temperature=temp,
        dashscope_api_key=api_key
    )
    
    # 构建RAG链（官方标准写法）
    rag_chain = (
        {"context": retriever, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )
    
    print("✅ RAG问答链构建完成")
    return rag_chain

# 主程序
if __name__ == "__main__":
    print("=" * 50)
    print(" 程序员学习笔记 RAG 系统启动（官方兼容版）")
    print("=" * 50)

    # 1. 加载笔记
    docs = load_all_notes()
    # 2. 切分文本
    chunks = split_docs(docs)
    # 3. 初始化向量库
    db = build_vector_db(chunks)
    # 4. 构建问答链
    rag_chain = build_rag_chain(db)

    print("\n🚀 初始化完成！输入问题开始聊天（输入 exit 退出）\n")

    while True:
        query = input("你 > ")
        if query.strip().lower() in ["exit", "quit", "q"]:
            print("👋 退出系统")
            break
        
        # 执行问答
        try:
            result = rag_chain.invoke(query)
            print(f"\nAI > {result}")
            
            # 显示来源（可选）
            source_docs = db.similarity_search(query, k=3)
            print("\n--- 来源笔记 ---")
            for doc in source_docs:
                print(f"- {doc.metadata['source']}")
            print("-" * 50, "\n")
        except Exception as e:
            print(f"❌ 回答出错：{str(e)}")
            print("请检查网络或API密钥配置，重试输入问题\n")
