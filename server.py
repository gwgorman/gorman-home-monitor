#!/usr/bin/env python3
"""Office monitor with optional local Sonos controls and private Meross credentials."""
from api_retry import RetrySchedule
import datetime as dt
import ipaddress
import json
import math
import os
import socket
from pathlib import Path
import threading
import time
import urllib.request
from urllib.parse import parse_qs, urlsplit
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from zoneinfo import ZoneInfo
from meross_status import MerossStatus, apply_device_config
from alexa_status import read_alexa_snapshot
from office_sonos import SonosController
import office_telemetry
from flight_telemetry import FlightTelemetryService
from satellite_telemetry import SatelliteTelemetryService

ROOT=Path(__file__).resolve().parent
CONFIG=Path(os.environ.get('HOME_MONITOR_CONFIG',str(Path.home()/'.config'/'home-monitor')))
CONFIG.mkdir(parents=True,exist_ok=True,mode=0o700)
TZ=ZoneInfo(os.environ.get('HOME_MONITOR_TIMEZONE','UTC'))
SITE_LAT=float(os.environ.get('HOME_MONITOR_LAT','0.0'))
SITE_LON=float(os.environ.get('HOME_MONITOR_LON','0.0'))
LOCATION=os.environ.get('HOME_MONITOR_LOCATION','Configured location')
KITCHEN_URL=os.environ.get('HOME_MONITOR_KITCHEN_URL','http://kitchen.local:8765/api/dashboard')
LAN=ipaddress.ip_network(os.environ.get('HOME_MONITOR_LAN','127.0.0.0/8'))
HOSTS=set(os.environ.get('HOME_MONITOR_HOSTS','localhost:8780,127.0.0.1:8780').lower().split(','))

def read(address):
    with urllib.request.urlopen(urllib.request.Request(address,headers={'User-Agent':'GormanHomeMonitor/1.0 (personal home display)','Accept':'application/geo+json,application/json'}),timeout=12) as response:
        return json.load(response)

class Monitor:
    def __init__(self):
        self.lock=threading.RLock();self.stop=threading.Event();self.sources={}
        self.meross=MerossStatus(CONFIG/'meross-credentials.json')
        self.music=SonosController()
        self.station=office_telemetry.TelemetryService(history_path=CONFIG/'weather-history.json')
        self.flights=FlightTelemetryService();self.flights.set_weather_enabled(True)
        self.space=SatelliteTelemetryService(cache_dir=str(CONFIG/'space-cache'))
    def start(self):
        self.station.start();self.flights.start();self.space.start();self.meross.start();self.music.start()
        for name,interval,job in [('kitchen',30,lambda:read(KITCHEN_URL)),('alerts',60,self.alerts),('forecast',600,self.forecast)]:
            threading.Thread(target=self.worker,args=(name,interval,job),daemon=True).start()
    def worker(self,name,interval,job):
        retry=RetrySchedule(interval)
        while not self.stop.is_set():
            try:
                result=job()
                with self.lock:self.sources[name]={'state':'live','updated':time.time(),'data':result}
                retry.success()
            except Exception as exc:
                with self.lock:self.sources[name]={**self.sources.get(name,{}),'state':'unavailable','error':type(exc).__name__}
                retry.failure(exc)
            self.stop.wait(retry.remaining())
    def alerts(self):
        result=[]
        for entry in read(f'https://api.weather.gov/alerts/active?point={SITE_LAT},{SITE_LON}').get('features',[]):
            p=entry['properties'];expires=p.get('ends') or p.get('expires')
            end=dt.datetime.fromisoformat(expires.replace('Z','+00:00')).timestamp() if expires else 0
            if end>time.time():result.append({k:p.get(k,'') for k in ('event','headline','severity','instruction')}|{'expires':end})
        return result
    def forecast(self):
        point=read(f'https://api.weather.gov/points/{SITE_LAT},{SITE_LON}')['properties']
        hourly=read(point['forecastHourly'])['properties']['periods'][:48]
        periods=read(point['forecast'])['properties']['periods']
        days={}
        for p in periods:
            day=p['startTime'][:10]
            row=days.setdefault(day,{'date':day,'high':None,'low':None,'periods':[]})
            row['high' if p['isDaytime'] else 'low']=p['temperature'];row['periods'].append(p)
        return {'hourly':hourly,'days':list(days.values())[:5]}
    def snapshot(self):
        with self.lock:sources=dict(self.sources)
        if 'kitchen' in sources:
            try:device_config=json.loads((CONFIG/'device-tiles.json').read_text())
            except (OSError,ValueError):device_config={}
            alexa=read_alexa_snapshot(CONFIG/'alexa-status.json')
            sources['alexa']={key:alexa[key] for key in ('state','updated','discovery_at','coverage') if key in alexa}
            if not alexa:sources['alexa']={'state':'unavailable'}
            if alexa.get('group_entries'):
                device_config={**device_config,'group_entries':alexa['group_entries']}
            meross=self.meross.snapshot() if hasattr(self,'meross') else {}
            sources['kitchen']={**sources['kitchen'],'data':apply_device_config(sources['kitchen'].get('data',{}),device_config,meross,alexa.get('data',{}).get('items',[]))}
        flights=self.flights.snapshot();weather=flights.get('weather',{})
        tiles=weather.pop('tiles',{})
        weather['tiles']=[{'x':x,'y':y,'url':'/radar/%s/%s.png?v=%s'%(x,y,int(weather.get('updated',0)))} for x,y in tiles]
        alerts=sources.get('alerts',{})
        if alerts.get('data'):alerts={**alerts,'data':[a for a in alerts['data'] if a['expires']>time.time()]}
        try:waterguru=json.loads((CONFIG/'waterguru-reading.json').read_text())
        except (OSError,ValueError):waterguru={'state':'unavailable','message':'WaterGuru connection not configured','data':{}}
        return {**sources,'garage':self.meross.snapshot(),'waterguru':waterguru,'alerts':alerts,'location':LOCATION,'timezone':str(TZ),'station':self.station.snapshot(),'flights':flights,'space':self.space.snapshot(),'now':time.time()}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def allowed(self):
        peer=ipaddress.ip_address(self.client_address[0])
        if not (peer.is_loopback or peer in LAN):
            self.reply(b'Household network only',403,'text/plain');return False
        host=self.headers.get('Host','').lower()
        if host not in HOSTS:
            self.reply(b'Use the office monitor hostname',403,'text/plain');return False
        return True
    def do_GET(self):
        if not self.allowed():return
        path=self.path.split('?')[0]
        if path=='/api/music':
            room=parse_qs(urlsplit(self.path).query).get('room',[None])[0]
            return self.reply(json.dumps(self.server.monitor.music.snapshot(room)).encode(),200,'application/json')
        if path=='/api/garage':return self.reply(json.dumps(self.server.monitor.meross.snapshot(),allow_nan=False).encode(),200,'application/json')
        if path=='/api/space':return self.reply(json.dumps(self.server.monitor.space.snapshot(),allow_nan=False).encode(),200,'application/json')
        if path=='/api/status':return self.reply(json.dumps(self.server.monitor.snapshot(),allow_nan=False).encode(),200,'application/json')
        if path.startswith('/radar/'):
            try:
                parts=path.split('/');key=(int(parts[2]),int(parts[3].removesuffix('.png')))
                image=self.server.monitor.flights.snapshot()['weather']['tiles'][key]
                return self.reply(image,200,'image/png')
            except (ValueError,KeyError,IndexError):return self.reply(b'',404,'text/plain')
        static=(ROOT/'static').resolve()
        target=(static/('index.html' if path=='/' else path.lstrip('/'))).resolve()
        if target.parent not in (static,static/'flags',static/'logos'):return self.reply(b'',404,'text/plain')
        try:body=target.read_bytes()
        except OSError:return self.reply(b'',404,'text/plain')
        return self.reply(body,200,{'.html':'text/html','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png'}.get(target.suffix,'application/octet-stream'))
    def do_POST(self):
        if not self.allowed():return
        if self.path!='/api/music':return self.reply(b'Not found',404,'text/plain')
        origin=self.headers.get('Origin','')
        if origin not in {'http://'+h for h in HOSTS}|{'https://'+h for h in HOSTS}:
            return self.reply(b'Use the local Music page',403,'text/plain')
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=4096:raise ValueError('Invalid request size')
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('Expected JSON')
            data=json.loads(self.rfile.read(length))
            token=self.server.monitor.music.submit(data)
            return self.reply(json.dumps({'id':token,'state':'pending'}).encode(),202,'application/json')
        except (ValueError,TypeError) as exc:
            return self.reply(json.dumps({'error':str(exc)[:150]}).encode(),400,'application/json')
    def reply(self,body,status,kind):
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)

if __name__=='__main__':
    os.umask(0o077)
    monitor=Monitor();httpd=ThreadingHTTPServer(('0.0.0.0',8780),Handler);httpd.monitor=monitor;monitor.start()
    try:httpd.serve_forever()
    finally:monitor.stop.set();monitor.station.stop();monitor.flights.stop();monitor.space.stop();monitor.music.stop();httpd.server_close()
