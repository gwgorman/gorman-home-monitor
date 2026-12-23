"""Always-on NWS house-polygon warnings with durable, periodic LIFX reminders."""
import datetime as dt
import json
import os
from pathlib import Path
import time
import urllib.request

EVENTS = {'Tornado Warning', 'Severe Thunderstorm Warning'}
REPEAT_SECONDS = 300

def in_ring(x, y, ring):
    inside = False
    for a, b in zip(ring, ring[1:] + ring[:1]):
        ax, ay = a[:2]; bx, by = b[:2]
        cross = (x-ax)*(by-ay)-(y-ay)*(bx-ax)
        if abs(cross) < 1e-10 and min(ax,bx)<=x<=max(ax,bx) and min(ay,by)<=y<=max(ay,by):
            return True
        if (ay > y) != (by > y) and x < (bx-ax)*(y-ay)/(by-ay)+ax:
            inside = not inside
    return inside

def covers(geometry, lon, lat):
    if not geometry: return False
    kind = geometry.get('type'); coords = geometry.get('coordinates', [])
    polygons = [coords] if kind == 'Polygon' else coords if kind == 'MultiPolygon' else []
    return any(p and in_ring(lon,lat,p[0]) and not any(in_ring(lon,lat,h) for h in p[1:]) for p in polygons)

def qualifies(feature, lon, lat, now):
    p = feature.get('properties', {})
    if p.get('event') not in EVENTS or p.get('status') != 'Actual' or p.get('messageType') not in ('Alert','Update'):
        return False
    try:
        expires = dt.datetime.fromisoformat((p.get('ends') or p['expires']).replace('Z','+00:00')).timestamp()
        effective = dt.datetime.fromisoformat((p.get('effective') or p['sent']).replace('Z','+00:00')).timestamp()
    except (KeyError,ValueError,TypeError): return False
    return effective <= now < expires and covers(feature.get('geometry'),lon,lat)

def request(url, token=None, payload=None):
    headers = {'User-Agent':'GormanHomeMonitor/1.0 (https://ggorman.info)', 'Accept':'application/geo+json,application/json'}
    if token: headers['Authorization'] = 'Bearer ' + token.removeprefix('Bearer ').strip()
    body = None
    if payload is not None:
        headers['Content-Type']='application/json'; body=json.dumps(payload).encode()
    with urllib.request.urlopen(urllib.request.Request(url,data=body,headers=headers),timeout=15) as r:
        return json.load(r)

def save(path, value):
    temp = path.with_suffix('.tmp')
    with temp.open('w') as f: os.chmod(temp,0o600);json.dump(value,f)
    temp.replace(path)

class WarningLights:
    def __init__(self, config, lon, lat):
        if not (-180 <= lon <=180 and -90<=lat<=90) or (lon,lat)==(0,0): raise ValueError('House location required')
        self.config=Path(config); self.lon=lon;self.lat=lat
        self.path=self.config/'weather-warning-lights-state.json'
        try:self.state=json.loads(self.path.read_text())
        except (OSError,ValueError):self.state={'sent':{}}
    def tick(self):
        now=time.time()
        features=request(f'https://api.weather.gov/alerts/active?point={self.lat},{self.lon}').get('features',[])
        credentials=json.loads((self.config/'weather-warning-lights.json').read_text())
        matched=0;due={}
        for feature in features:
            if not qualifies(feature,self.lon,self.lat,now):continue
            matched+=1;p=feature['properties'];key=p.get('id') or feature.get('id')
            if not key:continue
            # Store the last successful reminder, including across service restarts.
            key=key+'|'+p.get('sent','')
            previous=self.state['sent'].get(key)
            if previous is not None and now-previous < REPEAT_SECONDS:continue
            due[key]=p['event']
        # Overlapping warnings need only one flash sequence in this poll.
        if due:
            response=request('https://api.lifx.com/v1/lights/all/effects/pulse',credentials['lifx_token'],
                             {'color':'red','from_color':'white','cycles':5,'period':1,'persist':False,'power_on':True})
            results=response if isinstance(response,list) else response.get('results',[])
            if not results or not any(r.get('status')=='ok' for r in results):
                raise RuntimeError('No LIFX light accepted warning pulse')
            self.state['sent'].update({key:now for key in due})
            self.state['last_pulse']=now
            self.state['last_event']=', '.join(sorted(set(due.values())))
            self.state['last_light_results']={s:sum(r.get('status')==s for r in results) for s in {r.get('status','unknown') for r in results}}
            save(self.path,self.state)
            print(f'Warning lights: five red flashes; {len(due)} warning(s); {self.state["last_event"]}',flush=True)
        self.state['sent']={k:v for k,v in self.state['sent'].items() if now-v<30*86400}
        self.state.update(last_check=now,state='live',matching_warnings=matched)
        self.state.pop('error',None);save(self.path,self.state)
    def run(self):
        while True:
            try:self.tick();delay=60
            except Exception as exc:
                self.state.update(state='unavailable',error=type(exc).__name__,last_attempt=time.time())
                save(self.path,self.state);delay=60
            time.sleep(delay)

if __name__=='__main__':
    WarningLights(os.environ.get('HOME_MONITOR_CONFIG',str(Path.home()/'.config/home-monitor')),
                  float(os.environ['HOME_MONITOR_LON']),float(os.environ['HOME_MONITOR_LAT'])).run()
