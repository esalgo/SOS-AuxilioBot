from langchain_openai import OpenAIEmbeddings
from langchain_core.documents import Document
from supabase import create_client
from dotenv import load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter
import os, time

load_dotenv()

supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_SECRET_KEY"))
embeddings = OpenAIEmbeddings(model="text-embedding-3-small")

# Frequently asked first aid questions with verified medical responses
FAQ = [
    {
        "query": "¿Qué hago si alguien tiene un paro cardíaco?",
        "response": "En un paro cardíaco actúa inmediatamente: 1) Llama al 123 (Colombia). 2) Inicia RCP: 30 compresiones en el centro del pecho a ritmo fuerte y rápido (100-120/min). 3) Da 2 ventilaciones de rescate (si estás entrenado). 4) Continúa ciclos de 30:2 hasta que llegue ayuda. Si hay un desfibrilador (DEA) disponible, úsalo de inmediato."
    },
    {
        "query": "¿Cómo hago la maniobra de Heimlich?",
        "response": "Para la maniobra de Heimlich en adulto consciente: 1) Párate detrás de la persona. 2) Coloca un pie adelante para apoyo. 3) Rodea su cintura con tus brazos. 4) Pon un puño cerrado entre ombligo y esternón. 5) Cubre el puño con la otra mano y jala con fuerza hacia adentro y arriba. Repite hasta expulsar el objeto. En bebés menores de 1 año usa golpes en la espalda, no esta maniobra."
    },
    {
        "query": "¿Cómo controlo una hemorragia o sangrado abundante?",
        "response": "Para controlar una hemorragia: 1) Aplica presión directa sobre la herida con un paño limpio o gasa. 2) Mantén la presión constante durante 10-15 minutos sin levantar el paño. 3) Eleva el miembro afectado por encima del nivel del corazón si es posible. 4) Si el paño se empapa, agrega uno encima sin retirar el primero. 5) Llama al 123 si el sangrado no cede o es muy abundante. No uses torniquetes caseros salvo en extremidades con sangrado masivo."
    },
    {
        "query": "¿Qué hago si alguien tiene una convulsión?",
        "response": "Durante una convulsión: 1) Mantén la calma y cronometra la duración. 2) Aleja objetos peligrosos del entorno. 3) Pon algo suave bajo su cabeza. 4) Gira a la persona de lado (posición de recuperación) para evitar que se ahogue. 5) NO introduzcas nada en su boca. Llama al 123 si: la convulsión dura más de 5 minutos, hay convulsiones repetidas, la persona no recobra la conciencia, o es la primera vez."
    },
    {
        "query": "¿Cómo trato una quemadura?",
        "response": "Para quemaduras leves (1° grado - enrojecimiento): 1) Enfría con agua fría (no helada) durante 10-20 minutos. 2) No uses hielo, crema dental ni mantequilla. 3) Cubre con gasa estéril húmeda. 4) Administra analgésico si hay dolor. Busca atención médica urgente si: la quemadura es grande (mayor al 1% del cuerpo), profunda (ampollas o piel carbonizada), está en cara/manos/genitales, o fue causada por químicos o electricidad."
    },
    {
        "query": "¿Qué es el IMC y cómo se calcula?",
        "response": "El IMC (Índice de Masa Corporal) es una medida que relaciona el peso y la altura para evaluar si el peso es saludable. Fórmula: IMC = peso(kg) / altura(m)². Interpretación: Menos de 18.5 = Bajo peso. 18.5 a 24.9 = Peso normal. 25 a 29.9 = Sobrepeso. 30 o más = Obesidad. Puedes pedirme que lo calcule dándome tu peso en kg y altura en cm."
    },
    {
        "query": "¿Cuál es la frecuencia respiratoria normal?",
        "response": "La frecuencia respiratoria normal varía por edad: Adultos: 12-20 respiraciones por minuto. Niños (1-12 años): 20-30 rpm. Lactantes (menos de 1 año): 30-60 rpm. Menos de lo normal se llama bradipnea y puede indicar emergencia. Más de lo normal se llama taquipnea y puede indicar dificultad respiratoria, infección o ansiedad. Puedo evaluar la frecuencia respiratoria si me das el número de respiraciones por minuto."
    },
    {
        "query": "¿Cómo actuar ante una fractura o hueso roto?",
        "response": "Ante una posible fractura: 1) Inmoviliza la zona afectada en la posición en que está — no intentes alinear el hueso. 2) Aplica frío envuelto en tela para reducir la inflamación (no directo sobre la piel). 3) Si hay herida abierta, cúbrela con gasa limpia. 4) Eleva el miembro si es posible. 5) Lleva a urgencias o llama al 123. NO muevas al paciente si sospechas fractura de columna o cuello."
    },
]


def seed():
    print(f"Seeding semantic cache with {len(FAQ)} first aid FAQ entries...\n")

    for i, item in enumerate(FAQ):
        vector = embeddings.embed_query(item["query"])
        supabase.table("semantic_cache").insert({
            "query_text":      item["query"],
            "query_embedding": vector,
            "response":        item["response"]
        }).execute()
        print(f"  [{i+1}/{len(FAQ)}] {item['query'][:60]}...")
        time.sleep(0.1)

    print(f"\nCache seeded with {len(FAQ)} entries\n")

    # Insert FAQ responses as RAG chunks so the vector store can also retrieve them
    docs = [
        Document(page_content=item["response"], metadata={"source": "faq"})
        for item in FAQ
    ]
    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    chunks = splitter.split_documents(docs)

    print(f"Inserting {len(chunks)} chunks into RAG...\n")
    for i, chunk in enumerate(chunks):
        vector = embeddings.embed_query(chunk.page_content)
        supabase.table("rag_documents").insert({
            "content":    chunk.page_content,
            "embedding":  vector,
            "metadata":   chunk.metadata,
            "source_url": chunk.metadata.get("source", "faq")
        }).execute()
        print(f"  [{i+1}/{len(chunks)}] chunk saved")
        time.sleep(0.1)

    print(f"\nRAG updated with {len(chunks)} FAQ chunks")


if __name__ == "__main__":
    seed()