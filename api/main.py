from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routers import import_flow, analysis_task, qa, reports, audit, data_center
from .database import engine, Base

# Create tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title="资金流水研判分析平台")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(import_flow.router)
app.include_router(data_center.router)
app.include_router(analysis_task.router)
app.include_router(qa.router)
app.include_router(reports.router)
app.include_router(audit.router)

@app.get("/")
def read_root():
    return {"message": "Welcome to Fund Analysis Platform API"}
