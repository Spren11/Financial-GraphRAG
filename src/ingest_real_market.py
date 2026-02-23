import yfinance as yf
from groq import Groq
from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, Distance, VectorParams
from sentence_transformers import SentenceTransformer
import json
import uuid
import time

# ตั้งค่าการเชื่อมต่อทั้งหมด
# เปลี่ยนจาก Gemini มาใช้ Groq
groq_client = Groq(api_key="YOUR_GROQ_API_KEY")

qdrant = QdrantClient(url="http://localhost:")
embed_model = SentenceTransformer('all-MiniLM-L6-v2')

URI = "bolt://localhost:"
AUTH = ("", "YOUR_NEO4J_PASSWORD")
neo4j_driver = GraphDatabase.driver(URI, auth=AUTH)

TICKERS = ["NVDA", "BTC-USD", "TSLA"]

collection_name = "financial_news"
if not qdrant.collection_exists(collection_name):
    qdrant.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=384, distance=Distance.COSINE),
    )
    print(f" สร้าง Qdrant Collection ใหม่: {collection_name}")

# ฟังก์ชันหลักสำหรับ Pipeline (Groq Version)
def extract_graph_with_groq(text):
    prompt = f"""
    วิเคราะห์ข่าวการเงินต่อไปนี้และสกัด Entity และ Relationship ให้อยู่ในรูปแบบ JSON ตามโครงสร้างนี้เท่านั้น:
    {{
        "entities": [ {{"id": "ชื่อ", "label": "ประเภท (เช่น Company, Crypto, Person, Trend)"}} ],
        "relationships": [ {{"source": "ต้นทาง", "target": "ปลายทาง", "type": "ความสัมพันธ์ (เช่น PARTNERED_WITH, INCREASED, DECREASED)"}} ]
    }}
    ข่าว: "{text}"
    """
    try:
        # เรียกใช้โมเดล Llama 3 ผ่าน Groq แบบบังคับ JSON
        response = groq_client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama-3.3-70b-versatile",
            response_format={"type": "json_object"},
            temperature=0.1 # ใช้ค่าต่ำๆ เพื่อความแม่นยำในการดึงข้อมูล
        )
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        print(f"  สกัดข้อมูลกราฟพลาด: {e}")
        return {"entities": [], "relationships": []}

def save_to_databases(text, graph_data):
    # --- 1. Save to Qdrant (Vector) ---
    vector = embed_model.encode(text).tolist()
    point_id = str(uuid.uuid4())
    qdrant.upsert(
        collection_name="financial_news",
        points=[PointStruct(id=point_id, vector=vector, payload={"text": text, "source": "yahoo_finance"})]
    )

    # --- 2. Save to Neo4j (Graph) ---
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

# 3. รันการดึงข้อมูลและเข้าสู่ Pipeline
if __name__ == "__main__":
    print("--- เริ่มกระบวนการดึงข้อมูลตลาดจริง (Groq Pipeline) ---")
    
    for symbol in TICKERS:
        print(f"\nกำลังดึงข่าวของ: {symbol}...")
        ticker_obj = yf.Ticker(symbol)
        news_list = ticker_obj.news
        
        for i, news_item in enumerate(news_list[:3]):
            title = news_item.get("title") or news_item.get("content", {}).get("title", "")
            publisher = news_item.get("publisher") or news_item.get("content", {}).get("provider", {}).get("displayName", "Unknown")
            
            if not title:
                print(f"  [ข้าม] หาหัวข้อข่าวไม่พบ")
                continue
                
            full_text = f"[{publisher}] {title}"
            print(f"  [{i+1}/3] ประมวลผล: {full_text}")
            
            # ใช้ Groq สกัดข้อมูล
            graph_data = extract_graph_with_groq(full_text)
            save_to_databases(full_text, graph_data)
            print("  บันทึกลง DB สำเร็จ")
            
            # หน่วงเวลาแค่ 3 วิพอ เพราะ Groq เร็วและโควต้าเยอะ
            time.sleep(3)

    neo4j_driver.close()
    print("\n🎉 อัปเดตข้อมูลด้วย Groq เรียบร้อยแล้ว!")