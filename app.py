from flask import Flask,request,render_template
from pathlib import Path
from werkzeug.utils import secure_filename
import socket
import secrets

app = Flask(__name__)

#config
UPLOAD_F = Path("received")
UPLOAD_F.mkdir(exist_ok=True)



app.config["MAX_CONTENT_LENGTH"] = 1024**3 #1GB

TOKEN = secrets.token_urlsafe(16)

def get_local_ip():
    """Find Computers Local IP NETWORK"""
    s = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)

    try:
        s.connect(("192.0.21",80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()




