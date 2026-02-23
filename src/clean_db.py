from neo4j import GraphDatabase
from qdrant_client import QdrantClient


#ตั้งค่าการเชื่อมต่อ

qdrant = QdrantClient(url="http://localhost:")
collection_name = "financial_news"

URI = "bolt://localhost:"
AUTH = ("", "YOUR_NEO4J")


# ฟังก์ชันล้าง Qdrant (Vector DB)

def clean_qdrant():
    print("กำลังล้างข้อมูลใน Qdrant...")
    try:
        # ลบ Collection ทิ้งไปเลย (เดี๋ยวตอน Ingest สคริปต์เราจะสร้างใหม่ให้อัตโนมัติ)
        if qdrant.collection_exists(collection_name):
            qdrant.delete_collection(collection_name=collection_name)
            print("✅ ลบ Collection 'financial_news' ใน Qdrant เรียบร้อยแล้ว")
        else:
            print(" ไม่พบ Collection ใน Qdrant (อาจจะถูกลบไปแล้ว)")
    except Exception as e:
        print(f" Qdrant Error: {e}")


#ฟังก์ชันล้าง Neo4j (Graph DB)

def clean_neo4j():
    print("กำลังล้างข้อมูลใน Neo4j...")
    try:
        driver = GraphDatabase.driver(URI, auth=AUTH)
        with driver.session() as session:
            # คำสั่ง Cypher ทรงพลัง: MATCH (n) DETACH DELETE n
            # หมายถึง ค้นหาทุก Node (n) ตัดความสัมพันธ์ที่ติดอยู่ทั้งหมด (DETACH) แล้วลบทิ้ง (DELETE)
            session.run("MATCH (n) DETACH DELETE n")
        driver.close()
        print("ลบ Node และ Relationship ทั้งหมดใน Neo4j เรียบร้อยแล้ว")
    except Exception as e:
        print(f"Neo4j Error: {e}")

# เริ่มทำงาน
if __name__ == "__main__":
    print("--- 🧹 เริ่มต้นกระบวนการล้างฐานข้อมูล (Data Cleansing) ---")
    clean_qdrant()
    print("-" * 30)
    clean_neo4j()
    print("\n✨ ล้างไพ่เสร็จสิ้น! ฐานข้อมูลของคุณสะอาดเอี่ยมพร้อมรับข้อมูลใหม่แล้ว")