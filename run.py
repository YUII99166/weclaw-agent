from dotenv import load_dotenv
load_dotenv()
from api.server import app
import uvicorn
import os

host = os.getenv("API_HOST", "0.0.0.0")
port = int(os.getenv("API_PORT", "8000"))
uvicorn.run(app, host=host, port=port)
