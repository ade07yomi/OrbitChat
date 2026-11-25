"""OrbitChat multi-user TCP server. Newline-delimited JSON framing."""
import argparse, json, logging, os, re, socket, threading
from dataclasses import dataclass, field

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s', handlers=[logging.FileHandler('server.log', encoding='utf-8'), logging.StreamHandler()])
log = logging.getLogger('orbitchat')
USERNAME = re.compile(r'^[A-Za-z0-9_]{3,20}$')
MAX_LINE = 8192
clients = {}
lock = threading.RLock()

@dataclass
class Client:
    sock: socket.socket
    username: str
    send_lock: threading.Lock = field(default_factory=threading.Lock)

def send(client, obj):
    data = (json.dumps(obj, ensure_ascii=False) + '\n').encode('utf-8')
    with client.send_lock:
        client.sock.sendall(data)

def broadcast(obj, exclude=None):
    with lock: targets = list(clients.values())
    for c in targets:
        if c is exclude: continue
        try: send(c, obj)
        except OSError: cleanup(c)

def users_update():
    with lock: names = sorted(clients)
    broadcast({'type':'users','users':names})

def cleanup(c):
    if not c: return
    with lock:
        if clients.get(c.username) is c: clients.pop(c.username, None); removed=True
        else: removed=False
    try: c.sock.close()
    except OSError: pass
    if removed:
        log.info('DISCONNECT username=%s', c.username)
        broadcast({'type':'system','message':f'{c.username} left the room'})
        users_update()

def handle(conn, addr):
    c = None; buf = bytearray()
    try:
        conn.settimeout(300)
        while b'\n' not in buf:
            part = conn.recv(4096)
            if not part: return
            buf.extend(part)
            if len(buf) > MAX_LINE: return
        raw, _, rest = buf.partition(b'\n'); buf = bytearray(rest)
        hello = json.loads(raw.decode('utf-8'))
        name = hello.get('username','') if hello.get('type') == 'join' else ''
        if not isinstance(name,str) or not USERNAME.fullmatch(name):
            conn.sendall((json.dumps({'type':'error','message':'Username must be 3–20 letters, numbers or underscores.'})+'\n').encode()); return
        with lock:
            if name in clients:
                conn.sendall((json.dumps({'type':'error','message':'That username is already online.'})+'\n').encode()); return
            c = Client(conn,name); clients[name]=c
        log.info('CONNECT username=%s address=%s:%s',name,*addr)
        send(c, {'type':'welcome','message':f'Welcome to OrbitChat, {name}!','username':name})
        broadcast({'type':'system','message':f'{name} joined the room'}, exclude=c); users_update()
        while True:
            data = conn.recv(4096)
            if not data: break
            buf.extend(data)
            if len(buf)>MAX_LINE and b'\n' not in buf:
                send(c,{'type':'error','message':'Message frame is too large.'}); break
            while b'\n' in buf:
                raw,_,rest=buf.partition(b'\n'); buf=bytearray(rest)
                if not raw.strip(): continue
                try: obj=json.loads(raw.decode('utf-8'))
                except (UnicodeDecodeError,json.JSONDecodeError): send(c,{'type':'error','message':'Malformed JSON frame.'}); continue
                kind=obj.get('type')
                if kind=='chat':
                    msg=obj.get('message')
                    if not isinstance(msg,str) or not msg.strip(): send(c,{'type':'error','message':'Message cannot be empty.'}); continue
                    msg=msg.strip()
                    if len(msg)>2000: send(c,{'type':'error','message':'Message exceeds 2000 characters.'}); continue
                    log.info('CHAT username=%s chars=%d',name,len(msg))
                    broadcast({'type':'chat','username':name,'message':msg})
                elif kind=='leave': return
                else: send(c,{'type':'error','message':'Unknown message type.'})
    except (OSError, ValueError, UnicodeDecodeError) as e: log.warning('CLIENT_ERROR address=%s error=%s',addr,e)
    finally: cleanup(c)

def run(host,port):
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind((host,port)); s.listen()
        log.info('SERVER_START host=%s port=%d protocol=TCP',host,port)
        print(f'OrbitChat TCP server listening on {host}:{port}')
        try:
            while True:
                conn,addr=s.accept(); threading.Thread(target=handle,args=(conn,addr),daemon=True).start()
        except KeyboardInterrupt: log.info('SERVER_SHUTDOWN')
        finally:
            with lock: active=list(clients.values()); clients.clear()
            for c in active:
                try: c.sock.shutdown(socket.SHUT_RDWR); c.sock.close()
                except OSError: pass
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--host',default=os.getenv('CHAT_BIND_HOST','0.0.0.0')); p.add_argument('--port',type=int,default=int(os.getenv('CHAT_PORT','5000'))); a=p.parse_args(); p.error if not 1<=a.port<=65535 else None; run(a.host,a.port)
