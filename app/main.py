from fastapi import FastAPI

from dotenv import load_dotenv

from app.controllers import health_controller, document_controller

load_dotenv()

from app.configs.settings import get_settings

settings = get_settings()

app = FastAPI(title=settings.app_name)

app.include_router(health_controller.router)
app.include_router(document_controller.router)


@app.get("/")
def hello() -> dict[str, str]:
    return {"message": "Hello, World!"}


def main() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
