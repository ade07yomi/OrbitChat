"""Send 100 numbered frames over TCP or UDP and record delivery/order/latency.
Run: python transport_benchmark.py server --protocol tcp|udp --port 6000
     python transport_benchmark.py client --protocol tcp|udp --count 100 --port 6000 --csv results.csv
Use only on localhost or networks you are authorized to test.
"""
import argparse,csv,json,socket,time,threading

def server(a):
    typ=socket.SOCK_STREAM if a.protocol=='tcp' else socket.SOCK_DGRAM
    with socket.socket(socket.AF_INET,typ) as s:
        s.bind((a.host,a.port)); print(f'{a.protocol.upper()} benchmark listening on {a.host}:{a.port}')
        if a.protocol=='tcp':
            while True:
                c,addr=s.accept()
                with c:
                    data=b''
                    while True:
                        part=c.recv(4096)
                        if not part: break
                        data+=part
                        while b'\n' in data:
                            line,_,data=data.partition(b'\n')
                            try: m=json.loads(line); c.sendall((json.dumps({'seq':m['seq'],'sent_ns':m['sent_ns']})+'\n').encode())
                            except Exception: pass
        else:
            while True:
                data,addr=s.recvfrom(2048)
                try: m=json.loads(data); s.sendto(json.dumps({'seq':m['seq'],'sent_ns':m['sent_ns']}).encode(),addr)
                except Exception: pass

def client(a):
    typ=socket.SOCK_STREAM if a.protocol=='tcp' else socket.SOCK_DGRAM
    s=socket.socket(socket.AF_INET,typ); s.settimeout(a.timeout)
    if a.protocol=='tcp': s.connect((a.host,a.port))
    received={}; lat=[]
    for n in range(a.count):
        now=time.perf_counter_ns(); payload=json.dumps({'seq':n,'sent_ns':now}).encode()
        try:
            if a.protocol=='tcp': s.sendall(payload+b'\n')
            else: s.sendto(payload,(a.host,a.port))
            if a.protocol=='tcp':
                buf=b''
                while b'\n' not in buf:
                    part=s.recv(4096)
                    if not part: break
                    buf+=part
                line,_,_=buf.partition(b'\n'); reply=json.loads(line)
            else: reply=json.loads(s.recvfrom(2048)[0])
            received[reply['seq']]=True; lat.append((time.perf_counter_ns()-reply['sent_ns'])/1e6)
        except socket.timeout: pass
    s.close(); ordered=list(received); lost=a.count-len(ordered); in_order=ordered==sorted(ordered)
    print(f'protocol={a.protocol} sent={a.count} received={len(ordered)} lost={lost} in_order={in_order} avg_rtt_ms={sum(lat)/len(lat):.3f}' if lat else f'protocol={a.protocol} sent={a.count} received=0 lost={a.count}')
    if a.csv:
        with open(a.csv,'w',newline='') as f:
            w=csv.writer(f);w.writerow(['protocol','sent','received','lost','in_order','average_rtt_ms']);w.writerow([a.protocol,a.count,len(ordered),lost,in_order,(sum(lat)/len(lat) if lat else '')])
if __name__=='__main__':
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='mode',required=True)
    for mode in ('server','client'):
        q=sub.add_parser(mode);q.add_argument('--protocol',choices=['tcp','udp'],required=True);q.add_argument('--host',default='127.0.0.1');q.add_argument('--port',type=int,default=6000)
        if mode=='client': q.add_argument('--count',type=int,default=100);q.add_argument('--timeout',type=float,default=.5);q.add_argument('--csv')
    a=p.parse_args();server(a) if a.mode=='server' else client(a)
