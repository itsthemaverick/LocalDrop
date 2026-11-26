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

@app.route("/")
def home():
    return render_template("index.html",token=TOKEN)

@app.route("/upload/<token>",methods=["POST"])
def upload(token):
    #verify access token
    if not secrets.compare_digest(token,TOKEN):
        return "Unauthorized",403

    if "files" not in request.files:
        return "NO files received",400


    files = request.files.getlist("files")
    saved = []


    for file in files:
        if not file.filename:
            continue

        filename = secure_filename(file.filename)

        if not filename:
            continue

        destination = UPLOAD_F/filename


        #Avoid Overwriting Files that already exist 

        if destination.exists():
            stem = destination.stem
            suffix = destination.suffix
            counter = 1


            while destination.exists():
                destination = UPLOAD_F/f"{stem}_{counter}{suffix}"
                counter+=1

        file.save(destination)
        saved.append(destination.name)

    return {"status": "success","files" : saved}


if __name__ =="__main__":

    ip = get_local_ip()

    print("\n ======= AIRDROP ========")
    print(f"Server : http://{ip}:5000")
    print(f"Upload Token : {TOKEN}")


    app.run(host="0.0.0.0",port=5000,debug=False)