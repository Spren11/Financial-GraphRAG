import json
import google.generativeai as genai
from neo4j import GraphDatabase


# ตั้งค่า API และ Database
# ใส่ API Key ของ Gemini (รับฟรีได้ที่ Google AI Studio)
genai.configure(api_key="YOUR_GEMINI")

# เลือกโมเดลและบังคับให้ออกเป็น JSON
model = genai.GenerativeModel(
    'gemini-2.5-flash',
    generation_config={"response_mime_type": "application/json"}
)

# ตั้งค่า Neo4j
URI = "bolt://localhost:"
AUTH = ("", "YOUR_NEO4J_PASSWORD")

# ข้อความข่าวการเงินชุดเดิมที่เราเพิ่งทำ Vector ไป
financial_texts = [
    "บริษัท TechCorp ประกาศเข้าซื้อกิจการ DataStream ด้วยมูลค่า 500 ล้านเหรียญสหรัฐ เพื่อเสริมความแข็งแกร่งด้าน AI",
    "ธนาคารกลางประกาศขึ้นอัตราดอกเบี้ย 0.25% ในการประชุมล่าสุด ส่งผลให้ตลาดหุ้นผันผวน",
    "หุ้นของบริษัท GreenEnergy พุ่งขึ้น 15% หลังจากรายงานผลประกอบการไตรมาส 3 ที่ทะลุเป้าหมาย"
]


#ฟังก์ชันสกัดข้อมูลด้วย Gemini
def extract_graph_data(text):
    prompt = f"""
    วิเคราะห์ข้อความต่อไปนี้และสกัด Entity (เอนทิตี) และ Relationship (ความสัมพันธ์) 
    ให้อยู่ในรูปแบบ JSON ตามโครงสร้างนี้เท่านั้น:
    {{
        "entities": [
            {{"id": "ชื่อเอนทิตี", "label": "ประเภท เช่น Company, Organization, Indicator, Trend"}}
        ],
        "relationships": [
            {{"source": "ชื่อเอนทิตีต้นทาง", "target": "ชื่อเอนทิตีปลายทาง", "type": "ประเภทความสัมพันธ์ เช่น ACQUIRED, INCREASED, AFFECTS"}}
        ]
    }}
    
    ข้อความ: "{text}"
    """
    
    # ส่ง Prompt ให้ Gemini ประมวลผล
    response = model.generate_content(prompt)
    try:
        return json.loads(response.text)
    except json.JSONDecodeError:
        print(" เกิดข้อผิดพลาดในการแปลง JSON จากโมเดล")
        return {"entities": [], "relationships": []}

# ฟังก์ชันนำเข้าข้อมูลลง Neo4j
def insert_into_neo4j(graph_data):
    driver = GraphDatabase.driver(URI, auth=AUTH)
    
    with driver.session() as session:
        # 3.1 สร้าง Nodes (Entities)
        for entity in graph_data.get("entities", []):
            # ใช้ MERGE เพื่อป้องกันการสร้าง Node ซ้ำ
            query = f"MERGE (n:`{entity['label']}` {{id: $id}})"
            session.run(query, id=entity["id"])
            
        # 3.2 สร้าง Edges (Relationships)
        for rel in graph_data.get("relationships", []):
            # โยงความสัมพันธ์ระหว่าง Node
            query = (
                f"MATCH (source {{id: $source_id}}) "
                f"MATCH (target {{id: $target_id}}) "
                f"MERGE (source)-[r:`{rel['type']}`]->(target)"
            )
            session.run(query, source_id=rel["source"], target_id=rel["target"])
            
    driver.close()

# เริ่มการทำงาน
if __name__ == "__main__":
    print("--- เริ่มกระบวนการสกัดและนำเข้า Graph Data ด้วย Gemini ---")
    for idx, text in enumerate(financial_texts):
        print(f"\nกำลังประมวลผลข่าวที่ {idx + 1}...")
        
        # 1. ให้ Gemini สกัดข้อมูล
        graph_data = extract_graph_data(text)
        print("ข้อมูลที่สกัดได้:", json.dumps(graph_data, ensure_ascii=False, indent=2))
        
        # 2. นำไปบันทึกลง Neo4j
        if graph_data.get("entities"):
            insert_into_neo4j(graph_data)
            print(" บันทึกลง Neo4j สำเร็จ!")
            
    print("\n🎉 กระบวนการทั้งหมดเสร็จสมบูรณ์!")