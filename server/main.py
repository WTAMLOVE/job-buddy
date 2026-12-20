import uvicorn

from app.main import app
from app.core.listen import listen_settings

if __name__ == "__main__":
    host, port = listen_settings("server")
    uvicorn.run(app, host=host, port=port, access_log=False)
