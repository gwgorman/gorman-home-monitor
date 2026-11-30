"""Local Sonos control: one bounded worker, cached HTTP reads, saved favorites only."""
import copy
import os
import queue
import secrets
import threading
import time
import unicodedata


def collection(title):
    text=unicodedata.normalize('NFKD',title).lower().replace('’',"'")
    if any(word in text for word in ('christmas','holiday','holly','xmas','navidad')):
        return 'Christmas'
    if '80' in text or 'eighties' in text:
        return "’80s"
    return 'All favorites'


class SonosController:
    ACTIONS={'favorite','play','pause','volume','mute','join','whole_house','ungroup','refresh','stop_all'}
    def __init__(self,discover=None,clock=time.monotonic):
        self.enabled=os.environ.get('HOME_MONITOR_MUSIC_ENABLED','1')!='0'
        self.christmas=os.environ.get('HOME_MONITOR_MUSIC_CHRISTMAS','1')!='0'
        self.discover_fn=discover;self.clock=clock;self.lock=threading.RLock()
        self.stop_event=threading.Event();self.commands=queue.Queue(maxsize=8)
        self.players={};self.favorites={};self.rooms={};self.results={};self.interest={}
        self.state='discovering' if self.enabled else 'disabled';self.updated=0;self.last_discovery=-1000;self.next_poll=0
    def start(self):
        if self.enabled:threading.Thread(target=self.worker,daemon=True,name='sonos-local').start()
    def stop(self):self.stop_event.set()
    def discover(self):
        if self.discover_fn is None:
            import soco
            soco.config.REQUEST_TIMEOUT=2
            found=soco.discover(timeout=4) or []
        else:found=self.discover_fn()
        players={};rows={}
        for player in found:
            try:
                if not player.is_visible:continue
                uid=player.uid;group=player.group
                players[uid]=player
                rows[uid]={'id':uid,'name':player.player_name,'coordinator':group.coordinator.uid,
                           'members':sorted(x.player_name for x in group.members if x.is_visible),
                           'volume':player.volume,'muted':player.mute,'state':'live','updated':time.time()}
            except Exception:continue
        if not players:raise RuntimeError('No Sonos rooms found')
        favorites=None
        for player in players.values():
            try:
                items=player.music_library.get_sonos_favorites(complete_result=True)
                favorites={x.item_id:x for x in items};break
            except Exception:continue
        with self.lock:
            self.players=players
            self.rooms={uid:{**self.rooms.get(uid,{}),**row} for uid,row in rows.items()}
            if favorites is not None:self.favorites=favorites
            self.favorites_state='live' if favorites is not None else 'unavailable'
            self.state='live';self.updated=time.time()
    def snapshot(self,room=None):
        with self.lock:
            if room in self.players:
                if self.clock()-self.interest.get(room,-1000)>10:self.next_poll=0
                self.interest[room]=self.clock()
            rooms=sorted(copy.deepcopy(list(self.rooms.values())),key=lambda x:x['name'].lower())
            for row in rooms:
                if row.get('state')=='live' and time.time()-row.get('playback_updated',0)>12:row['state']='refreshing'
            default=next((x['id'] for x in rooms if x['name'].lower()=='office'),rooms[0]['id'] if rooms else None)
            favorites=[]
            for uid,item in self.favorites.items():
                try:
                    playable=bool(item.reference.resources and item.reference.resources[0].uri)
                except Exception:playable=False
                favorites.append({'id':uid,'title':item.title,'collection':collection(item.title),'playable':playable})
            return {'enabled':self.enabled,'christmas':self.christmas,'state':self.state,'updated':self.updated,
                    'favorites_state':getattr(self,'favorites_state','discovering'),'default_room':default,
                    'rooms':rooms,'favorites':sorted(favorites,key=lambda x:x['title'].lower()),
                    'commands':copy.deepcopy(list(self.results.values())[-20:])}
    def submit(self,data):
        if not self.enabled:raise ValueError('Music controls are disabled')
        if not isinstance(data,dict) or data.get('action') not in self.ACTIONS:raise ValueError('Unknown music action')
        action=data['action'];room=data.get('room')
        with self.lock:
            if action not in ('refresh','stop_all') and room not in self.players:raise ValueError('Choose an available Sonos room')
            if action=='favorite' and data.get('favorite') not in self.favorites:raise ValueError('Favorite is unavailable; refresh favorites')
            if action=='volume' and (type(data.get('value')) is not int or not 0<=data['value']<=100):raise ValueError('Volume must be 0–100')
            if action=='mute' and type(data.get('value')) is not bool:raise ValueError('Mute must be true or false')
            if action=='join' and (not isinstance(data.get('rooms'),list) or not data['rooms'] or any(x not in self.players for x in data['rooms'])):raise ValueError('Select available rooms to add')
            if action in ('join','whole_house','ungroup') and data.get('confirm') is not True:raise ValueError('Confirm the grouping change first')
            # Playback can affect an existing group; require a separate explicit choice.
            if action in ('favorite','play','pause') and len(self.rooms.get(room,{}).get('members',[]))>1 and data.get('scope') not in ('room','group'):
                raise ValueError('Choose this room only or its current group')
            token=secrets.token_hex(8);command={**data,'id':token}
            try:self.commands.put_nowait(command)
            except queue.Full:raise ValueError('Sonos is busy; please wait')
            self.results[token]={'id':token,'state':'pending','message':'Sending to Sonos…'}
            while len(self.results)>20:self.results.pop(next(iter(self.results)))
            return token
    def apply(self,cmd):
        action=cmd['action']
        if action=='refresh':self.last_discovery=-1000;return 'Refreshing rooms and favorites'
        if action=='stop_all':return self.stop_all_music()
        player=self.players[cmd['room']]
        # Refresh actual topology immediately before any transport change.
        if action in ('favorite','play','pause'):
            group=player.group
            if len([p for p in group.members if p.is_visible])>1:
                if cmd.get('scope')=='room':player.unjoin()
                elif cmd.get('scope')!='group':raise ValueError('Grouping changed; choose playback scope again')
            target=player.group.coordinator
        else:target=player
        if action=='favorite':
            from soco.data_structures import to_didl_string
            item=self.favorites[cmd['favorite']];ref=item.reference
            if not ref.resources or not ref.resources[0].uri:raise ValueError('This favorite cannot be played')
            # Use original service metadata, including Sonos-managed authorization.
            if 'container' in ref.item_class:
                pos=target.add_to_queue(ref);target.play_from_queue(pos-1)
            else:target.play_uri(ref.resources[0].uri,meta=to_didl_string(ref),title=item.title)
        elif action=='play':target.play()
        elif action=='pause':target.pause()
        elif action=='volume':player.volume=cmd['value']
        elif action=='mute':player.mute=cmd['value']
        elif action=='ungroup':player.unjoin()
        elif action in ('join','whole_house'):
            coordinator=player.group.coordinator
            members=list(self.players) if action=='whole_house' else cmd['rooms']
            saved={uid:self.players[uid].volume for uid in members}
            changed=[]
            try:
                for uid in members:
                    other=self.players[uid]
                    if other.uid!=coordinator.uid and other.group.coordinator.uid!=coordinator.uid:
                        other.join(coordinator);changed.append(uid)
            finally:
                for uid in changed:
                    if self.players[uid].volume!=saved[uid]:self.players[uid].volume=saved[uid]
        self.poll(cmd['room'])
        return 'Sonos updated'
    def stop_all_music(self):
        groups={};failed=[];stopped=0;skipped=0
        for uid,player in list(self.players.items()):
            try:
                target=player.group.coordinator;groups[target.uid]=target
            except Exception:failed.append(self.rooms.get(uid,{}).get('name','Unavailable room'))
        for uid,target in groups.items():
            try:
                state=target.get_current_transport_info().get('current_transport_state')
                if state not in ('PLAYING','TRANSITIONING','PAUSED_PLAYBACK'):continue
                if target.is_playing_tv or target.is_playing_line_in:
                    skipped+=1;continue
                target.stop();stopped+=1
            except Exception:failed.append(self.rooms.get(uid,{}).get('name','Unavailable group'))
        with self.lock:
            for row in self.rooms.values():row['state']='refreshing'
        self.next_poll=0
        message='Stopped music in '+str(stopped)+' group'+('' if stopped==1 else 's')+'.'
        if skipped:message+=' TV / line-in left playing in '+str(skipped)+' group'+('' if skipped==1 else 's')+'.'
        if failed:raise ValueError(message+' Could not reach: '+', '.join(sorted(set(failed)))+'.')
        return message
    def poll(self,uid):
        player=self.players[uid]
        try:
            group=player.group;target=group.coordinator
            track=target.get_current_track_info();transport=target.get_current_transport_info()
            try:media=target.get_current_media_info()
            except Exception:media={}
            station=media.get('channel','')
            if not station:
                for favorite in self.favorites.values():
                    try:
                        if favorite.reference.resources[0].uri==media.get('uri'):station=favorite.title;break
                    except Exception:continue
            art=track.get('album_art','')
            # Only advertise ordinary HTTP(S) artwork; never expose stream/metadata URIs.
            if not art.startswith(('http://','https://')):art=''
            row={'id':uid,'name':player.player_name,'coordinator':target.uid,
                 'members':sorted(x.player_name for x in group.members if x.is_visible),
                 'volume':player.volume,'muted':player.mute,'state':'live','updated':time.time(),'playback_updated':time.time(),
                 'playback':transport.get('current_transport_state','UNKNOWN'),'station':str(station or 'Sonos')[:200],
                 'track':{k:str(track.get(k,'') or '')[:500] for k in ('title','artist','album')},'art':art}
            with self.lock:self.rooms[uid]={**self.rooms.get(uid,{}),**row}
        except Exception:
            with self.lock:
                if uid in self.rooms:self.rooms[uid]={**self.rooms[uid],'state':'unavailable'}
    def worker(self):
        while not self.stop_event.is_set():
            try:
                if self.clock()-self.last_discovery>=300:
                    self.last_discovery=self.clock()
                    try:self.discover()
                    except Exception:
                        with self.lock:self.state='unavailable'
                try:cmd=self.commands.get(timeout=.4)
                except queue.Empty:cmd=None
                if cmd:
                    try:message=self.apply(cmd);status='done'
                    except ValueError as exc:message=str(exc);status='error'
                    except Exception:message='Sonos did not complete the command. Check the room connection and try again.';status='error'
                    with self.lock:self.results[cmd['id']]={'id':cmd['id'],'state':status,'message':message}
                if self.clock()>=self.next_poll:
                    self.next_poll=self.clock()+4
                    with self.lock:active=[uid for uid,t in self.interest.items() if self.clock()-t<25 and uid in self.players]
                    for uid in active:self.poll(uid)
            except Exception:self.stop_event.wait(2)
