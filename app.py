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

