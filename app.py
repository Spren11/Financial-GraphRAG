import streamlit as st
from groq import Groq
from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, Distance, VectorParams
from sentence_transformers import SentenceTransformer
import json
import uuid
import time
import yfinance as yf


#ตั้งค่าหน้าเว็บ Streamlit
st.set_page_config(page_title="Financial GraphRAG", page_icon="📈", layout="centered")
st.title("Financial GraphRAG AI")
st.caption("แชทบอทวิเคราะห์ข่าวการเงินด้วยเทคโนโลยี Knowledge Graph และ Vector Database")


#โหลดโมเดลและการเชื่อมต่อ
@st.cache_resource
def init_connections():
    groq_client = Groq(api_key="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")
    qdrant = QdrantClient(url="http://localhost:6333")
    model = SentenceTransformer('all-MiniLM-L6-v2')
    neo4j_driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "password123"))
    return groq_client, qdrant, model, neo4j_driver

groq_client, qdrant, model, neo4j_driver = init_connections()

# ตรวจสอบและสร้าง Qdrant Collection ทันทีเมื่อเปิดแอป
if not qdrant.collection_exists("financial_news"):
    qdrant.create_collection(
        collection_name="financial_news",
        vectors_config=VectorParams(size=384, distance=Distance.COSINE),
    )

#ฟังก์ชันค้นหาข้อมูล (Retrieval)

def search_vector_db(query, top_k=3):
    try:
        if not qdrant.collection_exists("financial_news"):
            return []
        query_vector = model.encode(query).tolist()
        results = qdrant.query_points(
            collection_name="financial_news",
            query=query_vector,
            limit=top_k
        )
        return [res.payload["text"] for res in results.points]
    except Exception as e:
        print(f"Qdrant Error: {e}")
        return []

def extract_search_keywords(query):
    prompt = f"""
    คุณคือผู้เชี่ยวชาญด้านตลาดทุน หน้าที่ของคุณคือดึงชื่อบริษัท, สินทรัพย์, หรือชื่อย่อหุ้น (Ticker) จากประโยคต่อไปนี้ 
    และสร้างคำพ้องความหมาย (Synonyms) เช่น ชื่อเต็มคู่กับตัวย่อ (เช่น NVDA -> Nvidia, TSLA -> Tesla, BTC -> Bitcoin)
    
    ส่งออกเป็น JSON โครงสร้างนี้เท่านั้น:
    {{
        "keywords": ["คำที่ 1", "คำที่ 2", "คำที่ 3"]
    }}
    ประโยค: "{query}"
    """
    try:
        response = groq_client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama-3.3-70b-versatile",
            response_format={"type": "json_object"},
            temperature=0.1
        )
        result = json.loads(response.choices[0].message.content)
        return result.get("keywords", [query])
    except Exception:
        return [query]

def search_graph_db(query):
    graph_context = []
    try:
        keywords = extract_search_keywords(query)
        st.session_state.current_keywords = keywords 
        
        with neo4j_driver.session() as session:
            cypher = """
            UNWIND $keywords AS kw
            MATCH (n)-[r]->(m)
            WHERE toLower(n.id) CONTAINS toLower(kw) OR toLower(m.id) CONTAINS toLower(kw)
            RETURN n.id AS source, type(r) AS relation, m.id AS target LIMIT 10
            """
            results = session.run(cypher, keywords=keywords)
            for record in results:
                rel_str = f"{record['source']} -> {record['relation']} -> {record['target']}"
                if rel_str not in graph_context:
                    graph_context.append(rel_str)
    except Exception as e:
        print(f"Neo4j Error: {e}")
    return graph_context


#4. ฟังก์ชันดึงข่าวตลาดจริง (Ingestion)
def fetch_and_ingest_news(tickers):
    success_count = 0
    for symbol in tickers:
        try:
            ticker_obj = yf.Ticker(symbol)
            news_list = ticker_obj.news
            
            for i, news_item in enumerate(news_list[:3]):
                title = news_item.get("title") or news_item.get("content", {}).get("title", "")
                publisher = news_item.get("publisher") or news_item.get("content", {}).get("provider", {}).get("displayName", "Unknown")
                
                if not title: continue
                full_text = f"[{publisher}] {title}"
                
                # 1. ให้ Groq สกัด Graph
                prompt = f"""
                วิเคราะห์ข่าวการเงินต่อไปนี้และสกัด Entity และ Relationship ให้อยู่ในรูปแบบ JSON ตามโครงสร้างนี้เท่านั้น:
                {{
                    "entities": [ {{"id": "ชื่อ", "label": "ประเภท (เช่น Company, Crypto, Person, Trend)"}} ],
                    "relationships": [ {{"source": "ต้นทาง", "target": "ปลายทาง", "type": "ความสัมพันธ์ (เช่น PARTNERED_WITH, INCREASED, DECREASED)"}} ]
                }}
                ข่าว: "{full_text}"
                """
                resp = groq_client.chat.completions.create(
                    messages=[{"role": "user", "content": prompt}],
                    model="llama-3.3-70b-versatile",
                    response_format={"type": "json_object"},
                    temperature=0.1
                )
                graph_data = json.loads(resp.choices[0].message.content)
                
                # 2. บันทึกลง Qdrant
                vector = model.encode(full_text).tolist()
                qdrant.upsert(
                    collection_name="financial_news",
                    points=[PointStruct(id=str(uuid.uuid4()), vector=vector, payload={"text": full_text})]
                )
                
                # 3. บันทึกลง Neo4j
                with neo4j_driver.session() as session:
                    for entity in graph_data.get("entities", []):
                        session.run(f"MERGE (n:`{entity['label']}` {{id: $id}})", id=entity["id"])
                    for rel in graph_data.get("relationships", []):
                        cypher = """
                        MATCH (source {id: $source_id})
                        MATCH (target {id: $target_id})
                        MERGE (source)-[r:`%s`]->(target)
                        """ % rel['type']
                        session.run(cypher, source_id=rel["source"], target_id=rel["target"])
                
                success_count += 1
                time.sleep(2) # พักป้องกัน Rate Limit
        except Exception as e:
            st.error(f"เกิดข้อผิดพลาดในการดึงข่าว {symbol}: {e}")
    return success_count

#แถบเมนูด้านข้าง (Sidebar) สำหรับจัดการฐานข้อมูล
with st.sidebar:
    st.header("การตั้งค่าระบบ")
    st.markdown("จัดการข้อมูลใน GraphRAG ของคุณ")
    
    # ส่วนที่ 1: ดึงข้อมูลข่าวสาร
    st.subheader("ดึงข่าวเข้าฐานข้อมูล")
    ticker_input = st.text_input("ชื่อหุ้น/คริปโต (คั่นด้วยลูกน้ำ)", value="BTC-USD, NVDA")
    if st.button("ดึงข่าวล่าสุด", type="secondary", use_container_width=True):
        tickers = [t.strip() for t in ticker_input.split(",") if t.strip()]
        if tickers:
            with st.status("กำลังดึงข้อมูลและวิเคราะห์กราฟ...", expanded=True) as status:
                count = fetch_and_ingest_news(tickers)
                status.update(label=f"ดึงข่าวสำเร็จ {count} หัวข้อ!", state="complete", expanded=False)
            st.success(f"อัปเดตข้อมูลของ {', '.join(tickers)} เรียบร้อยแล้ว สามารถถามคำถามได้เลย!")
    
    st.divider()
    
    # ส่วนที่ 2: ล้างฐานข้อมูล
    if st.button("🗑️ ล้างฐานข้อมูลทั้งหมด", type="primary", use_container_width=True):
        with st.spinner("กำลังทำความสะอาดฐานข้อมูล..."):
            try:
                if qdrant.collection_exists("financial_news"):
                    qdrant.delete_collection(collection_name="financial_news")
                # สร้างใหม่ทันทีหลังลบทิ้ง เพื่อไม่ให้บั๊ก 404
                qdrant.create_collection(
                    collection_name="financial_news",
                    vectors_config=VectorParams(size=384, distance=Distance.COSINE),
                )
            except Exception as e:
                st.error(f"เกิดข้อผิดพลาดกับ Qdrant: {e}")
                
            try:
                with neo4j_driver.session() as session:
                    session.run("MATCH (n) DETACH DELETE n")
            except Exception as e:
                st.error(f"เกิดข้อผิดพลาดกับ Neo4j: {e}")
            
            st.session_state.messages = [
                {"role": "assistant", "content": "ฐานข้อมูลถูกล้างเรียบร้อยแล้วครับ! คุณสามารถใช้เมนู 'ดึงข่าวล่าสุด' เพื่อรับข้อมูลใหม่ได้เลย"}
            ]
            st.rerun()

st.sidebar.divider()
st.sidebar.caption("Powered by Python, Neo4j, Qdrant & Groq")

#5. ระบบแชทและสร้างคำตอบ
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": "สวัสดีครับ! ผมคือ AI วิเคราะห์ข่าวการเงิน มีหุ้นตัวไหนหรือข่าวอะไรให้ผมช่วยสรุปไหมครับ?"}]

for msg in st.session_state.messages:
    st.chat_message(msg["role"]).write(msg["content"])

user_query = st.chat_input("พิมพ์คำถามของคุณที่นี่ (เช่น สถานการณ์ของ NVDA เป็นอย่างไร?)")

if user_query:
    st.chat_message("user").write(user_query)
    st.session_state.messages.append({"role": "user", "content": user_query})

    with st.spinner("กำลังค้นหาข้อมูลจาก Vector และ Graph Database..."):
        vector_results = search_vector_db(user_query)
        graph_results = search_graph_db(user_query)
        
        context_text = "\n".join(vector_results) if vector_results else "ไม่มีข้อมูลเนื้อหาข่าว"
        context_graph = "\n".join(graph_results) if graph_results else "ไม่มีข้อมูลความสัมพันธ์ในกราฟ"

    prompt = f"""
    คุณเป็นนักวิเคราะห์การเงิน AI สรุปคำตอบเป็นภาษาไทยจากข้อมูลที่ให้มาเท่านั้น 
    
    ข้อมูลข่าว (Vector Context):
    {context_text}
    
    โครงข่ายความสัมพันธ์ (Graph Context):
    {context_graph}
    
    คำถาม: {user_query}
    """

    with st.spinner("กำลังวิเคราะห์และสรุปผล..."):
        try:
            response = groq_client.chat.completions.create(
                messages=[{"role": "user", "content": prompt}],
                model="llama-3.3-70b-versatile",
                temperature=0.3
            )
            answer = response.choices[0].message.content
        except Exception as e:
            answer = f"ขออภัยครับ AI ไม่สามารถตอบได้ในขณะนี้ (Error: {e})"
        
        with st.expander("ดูข้อมูลดิบที่ AI ใช้คิด (Sources)"):
            st.markdown(f"**Keywords ที่ระบบแกะได้:** `{st.session_state.get('current_keywords', [])}`")
            st.markdown("**จาก Qdrant (Vector):**")
            st.write(vector_results)
            st.markdown("**จาก Neo4j (Graph):**")
            st.write(graph_results)

        st.chat_message("assistant").write(answer)
        st.session_state.messages.append({"role": "assistant", "content": answer})