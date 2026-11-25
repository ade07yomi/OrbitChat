"""Command-line TCP client for testing OrbitChat independently of the desktop UI."""
import argparse,json,re,socket,threading
VALID=re.compile(r'^[A-Za-z0-9_]{3,20}$')
def send(sock,obj): sock.sendall((json.dumps(obj,ensure_ascii=False)+'\n').encode())
def receive(sock,stop):
    buf=bytearray()
    try:
        while not stop.is_set():
            data=sock.recv(4096)
            if not data: print('\n[server] disconnected'); break
            buf.extend(data)
            while b'\n' in buf:
                raw,_,rest=buf.partition(b'\n'); buf=bytearray(rest)
                try: m=json.loads(raw.decode())
                except Exception: continue
                t=m.get('type')
                if t=='chat': print(f"\n{m['username']}: {m['message']}")
                elif t=='users': print('\nOnline: '+', '.join(m.get('users',[])))
                else: print('\n'+m.get('message',str(m)))
    except OSError: pass
    finally: stop.set()
def main():
    p=argparse.ArgumentParser(); p.add_argument('--host',default='127.0.0.1'); p.add_argument('--port',type=int,default=5000); p.add_argument('--username'); a=p.parse_args()
    name=(a.username or input('Username: ')).strip()
    if not VALID.fullmatch(name): raise SystemExit('Username must be 3–20 letters, numbers or underscores.')
    s=socket.create_connection((a.host,a.port)); send(s,{'type':'join','username':name}); stop=threading.Event(); threading.Thread(target=receive,args=(s,stop),daemon=True).start()
    try:
        while not stop.is_set():
            msg=input('> ').strip()
            if msg=='/quit': send(s,{'type':'leave'}); break
            if msg: send(s,{'type':'chat','message':msg})
    except (EOFError,KeyboardInterrupt): pass
    finally: stop.set(); s.close()
if __name__=='__main__': main()
