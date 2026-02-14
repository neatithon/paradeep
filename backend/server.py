from fastapi import FastAPI, APIRouter, HTTPException, Request
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone

from src.core import get_predictor

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app
app = FastAPI(title="ParaDeep API", description="Paratope Prediction using BiLSTM-CNN")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ============== Models ==============

class ResidueResult(BaseModel):
    position: int
    amino_acid: str
    score: float
    is_paratope: bool

class PredictionResult(BaseModel):
    sequence: str
    chain_type: str
    residues: List[ResidueResult]
    paratope_count: int
    total_residues: int
    error: Optional[str] = None

class PredictionRequest(BaseModel):
    sequence: str
    chain_type: str = "H"  # H for heavy, L for light

class BatchPredictionRequest(BaseModel):
    sequences: List[PredictionRequest]

class HistoryEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str
    sequence_h: Optional[str] = None
    sequence_l: Optional[str] = None
    result_h: Optional[dict] = None
    result_l: Optional[dict] = None
    paratope_count_h: int = 0
    paratope_count_l: int = 0

class SampleSequence(BaseModel):
    name: str
    description: str
    heavy_chain: str
    light_chain: str

class VisitorInfo(BaseModel):
    ip: str
    user_agent: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    path: str = "/"


# ============== Sample Data ==============

SAMPLE_SEQUENCES = [
    {
        "name": "Trastuzumab (Herceptin)",
        "description": "Anti-HER2 therapeutic antibody for breast cancer",
        "heavy_chain": "EVQLVESGGGLVQPGGSLRLSCAASGFNIKDTYIHWVRQAPGKGLEWVARIYPTNGYTRYADSVKGRFTISADTSKNTAYLQMNSLRAEDTAVYYCSRWGGDGFYAMDYWGQGTLVTVSS",
        "light_chain": "DIQMTQSPSSLSASVGDRVTITCRASQDVNTAVAWYQQKPGKAPKLLIYSASFLYSGVPSRFSGSRSGTDFTLTISSLQPEDFATYYCQQHYTTPPTFGQGTKVEIK"
    },
    {
        "name": "Rituximab",
        "description": "Anti-CD20 antibody for lymphoma treatment",
        "heavy_chain": "QVQLQQPGAELVKPGASVKMSCKASGYTFTSYNMHWVKQTPGRGLEWIGAIYPGNGDTSYNQKFKGKATLTADKSSSTAYMQLSSLTSEDSAVYYCARSTYYGGDWYFNVWGAGTTVTVSA",
        "light_chain": "QIVLSQSPAILSASPGEKVTMTCRASSSVSYIHWFQQKPGSSPKPWIYATSNLASGVPVRFSGSGSGTSYSLTISRVEAEDAATYYCQQWTSNPPTFGGGTKLEIK"
    },
    {
        "name": "Pembrolizumab (Keytruda)",
        "description": "Anti-PD-1 checkpoint inhibitor",
        "heavy_chain": "QVQLVQSGVEVKKPGASVKVSCKASGYTFTNYYMYWVRQAPGQGLEWMGGINPSNGGTNFNEKFKNRVTLTTDSSTTTAYMELKSLQFDDTAVYYCARRDYRFDMGFDYWGQGTTVTVSS",
        "light_chain": "EIVLTQSPATLSLSPGERATLSCRASKGVSTSGYSYLHWYQQKPGQAPRLLIYLASYLESGVPARFSGSGSGTDFTLTISSLEPEDFAVYYCQHSRDLPLTFGGGTKVEIK"
    },
    {
        "name": "Adalimumab (Humira)",
        "description": "Anti-TNF-alpha for autoimmune diseases",
        "heavy_chain": "EVQLVESGGGLVQPGRSLRLSCAASGFTFDDYAMHWVRQAPGKGLEWVSAITWNSGHIDYADSVEGRFTISRDNAKNSLYLQMNSLRAEDTAVYYCAKVSYLSTASSLDYWGQGTLVTVSS",
        "light_chain": "DIQMTQSPSSLSASVGDRVTITCRASQGIRNYLAWYQQKPGKAPKLLIYAASTLQSGVPSRFSGSGSGTDFTLTISSLQPEDIATYYCSQRYNRAPYTFGQGTKVEIK"
    }
]


# ============== Routes ==============

@api_router.get("/")
async def root():
    return {"message": "ParaDeep API - Paratope Prediction Service"}

@api_router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "paradeep"}

@api_router.post("/predict", response_model=PredictionResult)
async def predict_single(request: PredictionRequest):
    """Predict paratope residues for a single antibody sequence"""
    try:
        predictor = get_predictor()
        result = predictor.predict(request.sequence, request.chain_type)
        return result
    except Exception as e:
        logger.error(f"Prediction error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/predict/batch", response_model=List[PredictionResult])
async def predict_batch(request: BatchPredictionRequest):
    """Predict paratopes for multiple sequences"""
    try:
        predictor = get_predictor()
        sequences = [{"sequence": s.sequence, "chain_type": s.chain_type} 
                     for s in request.sequences]
        results = predictor.predict_batch(sequences)
        return results
    except Exception as e:
        logger.error(f"Batch prediction error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/samples", response_model=List[SampleSequence])
async def get_sample_sequences():
    """Get sample antibody sequences for demo"""
    return SAMPLE_SEQUENCES

@api_router.post("/history")
async def save_history(entry: HistoryEntry):
    """Save a prediction to history"""
    try:
        doc = entry.model_dump()
        await db.prediction_history.insert_one(doc)
        return {"success": True, "id": entry.id}
    except Exception as e:
        logger.error(f"Save history error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/history", response_model=List[HistoryEntry])
async def get_history(limit: int = 20):
    """Get prediction history"""
    try:
        cursor = db.prediction_history.find(
            {}, {"_id": 0}
        ).sort("timestamp", -1).limit(limit)
        history = await cursor.to_list(length=limit)
        return history
    except Exception as e:
        logger.error(f"Get history error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.delete("/history/{entry_id}")
async def delete_history_entry(entry_id: str):
    """Delete a history entry"""
    try:
        result = await db.prediction_history.delete_one({"id": entry_id})
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Entry not found")
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Delete history error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.delete("/history")
async def clear_history():
    """Clear all prediction history"""
    try:
        await db.prediction_history.delete_many({})
        return {"success": True}
    except Exception as e:
        logger.error(f"Clear history error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/visit")
async def log_visit(request: Request):
    """Log a page visit and return total count"""
    try:
        visitor_data = {
            "ip": request.client.host,
            "user_agent": request.headers.get("user-agent", "unknown"),
            "timestamp": datetime.now(timezone.utc),
            "path": request.query_params.get("path", "/")
        }
        await db.visitors.insert_one(visitor_data)
        count = await db.visitors.count_documents({})
        return {"success": True, "total_visits": count}
    except Exception as e:
        logger.error(f"Log visit error: {e}")
        return {"success": False, "total_visits": 0}

@api_router.get("/stats")
async def get_stats(limit: int = 100):
    """Get visit statistics and logs"""
    try:
        total_visits = await db.visitors.count_documents({})
        recent_visitors = await db.visitors.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(length=limit)
        return {
            "total_visits": total_visits,
            "recent_visitors": recent_visitors
        }
    except Exception as e:
        logger.error(f"Get stats error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ======================
# Security & CORS
# ======================

@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    # Hide the server information
    if "Server" in response.headers:
        del response.headers["Server"]
    return response

# Include the router in the main app
app.include_router(api_router)

# CORS configuration
origins = os.environ.get('CORS_ORIGINS', '*').split(',')
allow_all = "*" in origins or os.environ.get('CORS_ALLOW_ALL', 'true').lower() == 'true'

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if allow_all else origins,
    allow_credentials=not allow_all, # credentials cannot be used with "*"
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
