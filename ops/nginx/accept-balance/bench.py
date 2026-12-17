import socket, subprocess, tempfile, time, collections, statistics
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
 for mode in ('on','off','reuse'):
  peaks=[]
  for k in range(4):
   with socket.socket() as test:
    test.bind(('127.0.0.1',0))
    port=test.getsockname()[1]
   conf=Path(d)/'nginx.conf'
   conf.write_text(f"""worker_processes 4;
pid nginx.pid;
error_log stderr error;
events {{worker_connections 512; multi_accept {'on' if mode=='on' else 'off'};}}
http {{access_log off; client_body_temp_path body; proxy_temp_path proxy; fastcgi_temp_path fastcgi; uwsgi_temp_path uwsgi; scgi_temp_path scgi;
server {{listen 127.0.0.1:{port} {'reuseport' if mode=='reuse' else ''}; location / {{ return 200 "$pid"; }} }} }}""")
   cmd=['/usr/sbin/nginx','-p',d+'/', '-c',str(conf),'-e','stderr','-g','daemon off;']
   subprocess.run(cmd+['-t'],check=True,capture_output=True)
   proc=subprocess.Popen(cmd)
   clients=[]
   try:
    time.sleep(.15)
    assert proc.poll() is None
    for _ in range(320):
     s=socket.create_connection(('127.0.0.1',port),timeout=2)
     clients.append(s)
    for s in clients:s.sendall(b'GET / HTTP/1.1\r\nHost: localhost\r\n\r\n')
    pids=collections.Counter()
    for s in clients:
     r=s.recv(2048)
     assert b'200 OK' in r
     pids[int(r.split(b'\r\n\r\n')[1])]+=1
    peaks.append(max(pids.values()))
    print(mode,sorted(pids.values()))
   finally:
    for s in clients:s.close()
    proc.terminate()
    proc.wait(4)
  print(mode,'median peak',statistics.median(peaks))
