from fastapi import FastAPI

app = FastAPI(title="Local Bunker Game API")


@app.get("/api/health")
def health_check():
    return {"status": "ok"}
