"""Read-only room/favorite inventory; never calls transport or grouping commands."""
import json
import soco
from soco import config
config.REQUEST_TIMEOUT=3
rooms=sorted(soco.discover(timeout=5) or [],key=lambda s:s.player_name.lower())
result={'rooms':[],'favorites':[]}
for s in rooms:
 try:
  result['rooms'].append({'name':s.player_name,'uid':s.uid,'ip':s.ip_address,'coordinator':s.group.coordinator.player_name,'volume':s.volume,'muted':s.mute,'visible':s.is_visible})
 except Exception as e:result['rooms'].append({'ip':s.ip_address,'error':type(e).__name__})
if rooms:
 favorite=rooms[0].music_library.get_sonos_favorites(max_items=500)
 result['favorite_count']=len(favorite)
 result['favorites']=[{'id':x.item_id,'title':x.title,'type':type(x).__name__} for x in favorite]
print(json.dumps(result,indent=2))
