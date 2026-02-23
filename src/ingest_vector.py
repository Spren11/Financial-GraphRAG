from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from sentence_transformers import SentenceTransformer
import uuid

# 1. โหลด Embedding Model (ใช้โมเดลขนาดเล็ก รันเร็ว เหมาะกับทดสอบ)
print("Loading Embedding Model...")
model = SentenceTransformer('all-MiniLM-L6-v2')

# 2. เชื่อมต่อ Qdrant
qdrant = QdrantClient(url="http://localhost:")
collection_name = "financial_news"

# สร้าง Collection ใหม่ (Dimension 384 ตรงกับโมเดล all-MiniLM-L6-v2)
if not qdrant.collection_exists(collection_name):
    qdrant.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=384, distance=Distance.COSINE),
    )
    print(f"Created Qdrant collection: {collection_name}")

# 3. ข้อมูลจำลอง (ตัวอย่างข่าวการเงิน)
financial_texts = [
    "บริษัท TechCorp ประกาศเข้าซื้อกิจการ DataStream ด้วยมูลค่า 500 ล้านเหรียญสหรัฐ เพื่อเสริมความแข็งแกร่งด้าน AI",
    "ธนาคารกลางประกาศขึ้นอัตราดอกเบี้ย 0.25% ในการประชุมล่าสุด ส่งผลให้ตลาดหุ้นผันผวน",
    "หุ้นของบริษัท GreenEnergy พุ่งขึ้น 15% หลังจากรายงานผลประกอบการไตรมาส 3 ที่ทะลุเป้าหมาย"
]

# 4. แปลงข้อความและบันทึกลง Qdrant
print("Embedding and inserting data...")
points = []
for text in financial_texts:
    # แปลงข้อความเป็น Vector (Embedding)
    vector = model.encode(text).tolist()
    
    # สร้างข้อมูลเพื่อเก็บลง Qdrant (ใช้ UUID เป็น ID)
    point = PointStruct(
        id=str(uuid.uuid4()),
        vector=vector,
        payload={"text": text, "source": "dummy_financial_news"} # เก็บข้อความต้นฉบับไว้ใน payload
    )
    points.append(point)

# นำเข้าข้อมูล
qdrant.upsert(
    collection_name=collection_name,
    points=points
)

print(f" Successfully inserted {len(points)} documents into Qdrant!")