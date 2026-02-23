from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct


# ทดสอบ Qdrant (Vector Database)
def test_qdrant():
    print("--- Testing Qdrant ---")
    try:
        # เชื่อมต่อ Qdrant (ค่าเริ่มต้นคือ localhost:)
        qdrant = QdrantClient(url="http://localhost:")
        collection_name = "test_collection"

        # สร้าง Collection ใหม่ (ถ้ามีอยู่แล้วจะข้ามไป)
        if not qdrant.collection_exists(collection_name):
            qdrant.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(size=4, distance=Distance.COSINE),
            )
            print(f"Created collection: '{collection_name}'")

        # ทดสอบใส่ข้อมูล Vector จำลอง
        qdrant.upsert(
            collection_name=collection_name,
            points=[
                PointStruct(id=1, vector=[0.1, 0.2, 0.3, 0.4], payload={"text": "Hello Qdrant!"})
            ]
        )
        print("Qdrant: Connected and inserted dummy vector successfully!\n")
    except Exception as e:
        print(f"Qdrant Error: {e}\n")

# ทดสอบ Neo4j (Graph Database)

def test_neo4j():
    print("--- Testing Neo4j ---")
    URI = "bolt://localhost:"
    AUTH = ("", "YOUR_NEO4J_PASSWORD") # <--- แก้ไขรหัสผ่านตรงนี้

    try:
        driver = GraphDatabase.driver(URI, auth=AUTH)
        driver.verify_connectivity()
        
        # ฟังก์ชันสำหรับสร้าง Node จำลอง
        def create_dummy_node(tx):
            tx.run("MERGE (a:TestNode {name: 'Hello Neo4j!'})")

        with driver.session() as session:
            # เขียนข้อมูล
            session.execute_write(create_dummy_node)
            # อ่านข้อมูลกลับมา
            result = session.run("MATCH (a:TestNode) RETURN a.name AS name LIMIT 1")
            for record in result:
                print(f"Neo4j: Connected and found node: '{record['name']}'\n")
        driver.close()
    except Exception as e:
        print(f"Neo4j Error: {e}\n")

# รันการทดสอบ
if __name__ == "__main__":
    test_qdrant()
    test_neo4j()