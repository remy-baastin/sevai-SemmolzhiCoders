from fastapi import FastAPI, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from fastapi.middleware.cors import CORSMiddleware
import json
import shutil
import os

from app.services.rag_service import RAGService
from app.services.data_service import DataService
from app.services.rpa_service import RPAService
from app.services.ocr_llm_service import OCRLLMService

app = FastAPI()

app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

print("⚡ Initializing Services...")
data_store = DataService()
rag_engine = RAGService()
rpa_engine = RPAService()
ocr_engine = OCRLLMService()
print("✅ All Services Ready!")

# --- MODELS ---
class UserProfile(BaseModel):
    name: str

class SchemeRequest(BaseModel):
    user_profile: UserProfile
    query: str
    history: List[str] = []

class ExecutionRequest(BaseModel):
    """
    Payload sent by the Frontend 'Start Application' button
    after the checklist is complete.
    """
    user_name: str
    target_scheme: str
    confirmed_data: Dict[str, Any] 

@app.get("/")
def home():
    return {"message": "Sev-ai Backend Ready 🚀"}

# --- 1. CHAT (Returns the Checklist) ---
@app.post("/api/chat")
async def chat_endpoint(request: SchemeRequest):
    try:
        # Ask Brain -> Returns "manifest" for the checklist
        response_json_str = rag_engine.recommend_schemes(request.user_profile, request.query, request.history)
        try:
            ai_response = json.loads(response_json_str)
        except:
            return {"response_text": response_json_str, "action": "NONE"}
        
        return ai_response

    except Exception as e:
        print(f"Chat Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# --- 2. EXECUTE RPA (Starts the Bot) ---
@app.post("/api/execute_rpa")
async def execute_rpa(request: ExecutionRequest):
    print(f"🚀 Execution Signal Received for: {request.target_scheme}")
    
    try:
        # 1. Fetch deep profile
        user_full_data = data_store.get_user_data(request.user_name)
        
        # 2. Merge UI Overrides (User confirmed data)
        rpa_payload = user_full_data
        if request.confirmed_data:
            # Simple merge logic (can be expanded)
            rpa_payload["ui_context"] = request.confirmed_data

        # 3. Launch Bot
        result = rpa_engine.apply_for_scheme(rpa_payload, scheme_name=request.target_scheme)
        
        return {
            "status": "success",
            "rpa_result": result,
            "message": "Automation cycle started."
        }

    except Exception as e:
        print(f"❌ Execution Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# --- 3. DOC UPLOAD (Updates the Checklist status) ---
@app.post("/api/extract_from_doc")
async def extract_from_doc(username: str, file: UploadFile = File(...)):
    print(f"📄 Processing File: {file.filename} for {username}")
    temp_filename = f"temp_{file.filename}"
    with open(temp_filename, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        extracted_data = ocr_engine.process_document(temp_filename)
        if extracted_data:
            data_store.update_user_data(username, extracted_data)
            os.remove(temp_filename)
            return {"status": "success", "data": extracted_data}
        else:
            os.remove(temp_filename)
            return {"status": "failed", "message": "Could not extract data."}
    except Exception as e:
        if os.path.exists(temp_filename): os.remove(temp_filename)
        raise HTTPException(status_code=500, detail=str(e))