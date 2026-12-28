import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from controllers.attachment_controller import ensure_uploads_dir
from routes.attachment_routes import router as attachment_router
from routes.auth_routes import router as auth_router
from routes.catalog_routes import router as catalog_router
from routes.comment_routes import router as comment_router
from routes.notification_routes import router as notification_router
from routes.report_routes import router as report_router
from routes.ticket_routes import router as ticket_router
from routes.user_routes import router as user_router

app = FastAPI(title="Hush Ticketing API")

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(ticket_router)
app.include_router(comment_router)
app.include_router(attachment_router)
app.include_router(notification_router)
app.include_router(catalog_router)
app.include_router(user_router)
app.include_router(report_router)

UPLOADS_DIR = ensure_uploads_dir()
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")


@app.get("/")
def root():
    return {"message": "Hush Ticketing API is running", "docs": "/docs"}


@app.get("/api/health")
@app.get("/health", include_in_schema=False)
def health_check():
    return {"status": "ok"}
