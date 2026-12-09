import os
import json
from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.prompts import PromptTemplate
from app.services.data_service import DataService
from langchain_groq import ChatGroq

class RAGService:
    def __init__(self):
        load_dotenv()
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            print("❌ CRITICAL: GROQ_API_KEY is missing!")

        self.embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
        self.db_path = "chroma_db"
        
        if os.path.exists(self.db_path):
            try:
                self.vector_store = Chroma(persist_directory=self.db_path, embedding_function=self.embeddings)
            except:
                 self.vector_store = None
        else:
            self.vector_store = None

        self.llm = ChatGroq(temperature=0, model_name="openai/gpt-oss-20b", groq_api_key=api_key)
        self.data_store = DataService()

    def recommend_schemes(self, simple_profile, user_query, history):
        try:
            user_name = getattr(simple_profile, 'name', str(simple_profile)) 
        except:
            user_name = "Unknown"

        # 1. Get User "Memory" (Uploaded Docs + Profile)
        rich_user_data = self.data_store.get_user_data(user_name)
        context_str = json.dumps(rich_user_data, indent=2)

        # 2. Get Knowledge Base (Scheme Info)
        if self.vector_store:
            try:
                docs = self.vector_store.similarity_search(user_query, k=5) 
                scheme_context = "\n".join([d.page_content for d in docs])
            except:
                scheme_context = "Database search failed."
        else:
            scheme_context = "No specific scheme database found."

        # --- THE "CHECKLIST MANIFEST" PROMPT ---
        template = """
        You are Sev-ai, a smart government consultant.
        
        --- USER DATABASE (What we have) ---
        {user_data}
        
        --- SCHEME KNOWLEDGE (Requirements) ---
        {scheme_info}
        
        --- HISTORY ---
        {history}

        --- CURRENT QUERY ---
        {query}
        
        --- INSTRUCTIONS ---
        0. explain user about the schemes available to them based on their profile and query.
        1. **Analyze Intent:** Does the user want to APPLY for a specific scheme?
        2. **If YES (Apply Intent):**
           - Do NOT trigger automation yet.
           - Set "action": "INITIATE_FLOW".
           - **Generate a Checklist (Manifest):**
             - List ALL documents/data needed for this specific scheme.
             - Compare with "USER DATABASE". Mark items as "available" or "missing".
        3. **If NO (General Query):**
           - Just answer the question. Set "action": "NONE".
        
        --- OUTPUT FORMAT (STRICT JSON) ---
        {{
            "response_text": "I've opened the application checklist for [Scheme Name]. Please review the missing documents.",
            "action": "INITIATE_FLOW" (or "NONE"),
            "target_scheme": "GST Registration" (or null),
            "manifest": {{
                "scheme_name": "GST Registration",
                "checklist": [
                    {{ "item": "PAN Card", "type": "document", "status": "available" (or "missing") }},
                    {{ "item": "Aadhaar Card", "type": "document", "status": "missing" }},
                    {{ "item": "Mobile Number", "type": "field", "status": "available", "value": "9876543210" }},
                    {{ "item": "Email ID", "type": "field", "status": "missing", "value": null }}
                ]
            }}
        }}
        """

        prompt = PromptTemplate(
            input_variables=["user_data", "scheme_info", "query", "history"],
            template=template
        )

        chain = prompt | self.llm
        try:
            history_str = "\n".join(history) if history else "No previous chat."
            response = chain.invoke({
                "user_data": context_str, 
                "scheme_info": scheme_context,
                "query": user_query,
                "history": history_str
            })
            
            content = response.content
            json_start = content.find('{')
            json_end = content.rfind('}') + 1
            if json_start != -1 and json_end != -1:
                return content[json_start:json_end]
            return content

        except Exception as e:
            print(f"❌ Chatbot Error: {e}")
            return json.dumps({"response_text": "Error.", "action": "NONE"})