from groq import Groq
from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

# ตั้งค่าการเชื่อมต่อทั้งหมด
groq_client = Groq(api_key="YOUR_GROQ_API_KEY")

qdrant = QdrantClient(url="http://localhost:")
model = SentenceTransformer('all-MiniLM-L6-v2')

URI = "bolt://localhost:"
AUTH = ("", "YOUR_NEO4J_PASSWORD")

# ค้นหาจาก Qdrant (Vector)
def search_vector_db(query, top_k=2):
    query_vector = model.encode(query).tolist()
    results = qdrant.query_points(
        collection_name="financial_news",
        query=query_vector,
        limit=top_k
    )
    return [res.payload["text"] for res in results.points]


# ค้นหาจาก Neo4j (Graph)
def search_graph_db(query):
    driver = GraphDatabase.driver(URI, auth=AUTH)
    graph_context = []
    
    with driver.session() as session:
        cypher = """
        MATCH (n)-[r]->(m)
        WHERE toLower($search_text) CONTAINS toLower(n.id)
        RETURN n.id AS source, type(r) AS relation, m.id AS target
        """
        results = session.run(cypher, search_text=query)
        for record in results:
            graph_context.append(f"{record['source']} -> {record['relation']} -> {record['target']}")
            
    driver.close()
    return graph_context

# สรุปคำตอบด้วย Groq
def ask_graphrag(question):
    print(f"\nคำถาม: {question}")
    print("-" * 50)
    
    vector_results = search_vector_db(question)
    graph_results = search_graph_db(question)
    
    context_text = "\n".join(vector_results) if vector_results else "ไม่มีข้อมูลเนื้อหา"
    context_graph = "\n".join(graph_results) if graph_results else "ไม่มีข้อมูลความสัมพันธ์"
    
    print(f"🔍 ข้อมูลจาก Qdrant:\n{context_text}\n")
    print(f"🕸️ ข้อมูลจาก Neo4j:\n{context_graph}\n")
    
    prompt = f"""
    คุณเป็นนักวิเคราะห์การเงิน AI สรุปคำตอบเป็นภาษาไทยจากข้อมูลที่ให้มาเท่านั้น 
    
    ข้อมูลข่าว (Vector Context):
    {context_text}
    
    โครงข่ายความสัมพันธ์ (Graph Context):
    {context_graph}
    
    คำถาม: {question}
    """
    
    # ส่งให้ Groq ประมวลผล
    response = groq_client.chat.completions.create(
        messages=[{"role": "user", "content": prompt}],
        model="llama-3.3-70b-versatile",
        temperature=0.3
    )
    
    print("คำตอบจาก GraphRAG (Powered by Groq):")
    print(response.choices[0].message.content)
    print("=" * 50)

# ทดสอบใช้งานจริง
if __name__ == "__main__":
    ask_graphrag("เกิดอะไรขึ้นกับหุ้น Tesla (TSLA) นักลงทุนสถาบันและรายย่อยมีท่าทีอย่างไร?")
    ask_graphrag("สถานการณ์ราคาของ Bitcoin ตอนนี้เป็นอย่างไร และปัจจัยอะไรที่อาจส่งผลกระทบ?")