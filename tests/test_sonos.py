import json
import queue
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from office_sonos import SonosController,collection

class Player:
    def __init__(self,uid,name,volume=20):
        self.uid=uid;self.player_name=name;self.volume=volume;self.mute=False;self.is_visible=True
        self.group=SimpleNamespace(coordinator=self,members=[self]);self.play=Mock();self.pause=Mock();self.stop=Mock();self.is_playing_tv=False;self.is_playing_line_in=False;self.unjoin=Mock(side_effect=self.solo);self.join=Mock(side_effect=self.join_to)
    def solo(self):self.group=SimpleNamespace(coordinator=self,members=[self])
    def join_to(self,other):self.group=other.group;self.volume=70 # emulate grouping that changes volume
    def get_current_track_info(self):return {'title':'Song','artist':'Artist','uri':'private-stream','album_art':'https://example.com/art.png'}
    def get_current_media_info(self):return {'channel':'Test station','uri':'private-stream'}
    def get_current_transport_info(self):return {'current_transport_state':'PLAYING'}

class SonosTests(unittest.TestCase):
    def setup_controller(self,grouped=False):
        c=SonosController();a=Player('office','Office',23);b=Player('living','Living Room',45)
        if grouped:a.group=b.group=SimpleNamespace(coordinator=b,members=[a,b])
        c.players={'office':a,'living':b};c.rooms={x.uid:{'id':x.uid,'name':x.player_name,'members':['Office','Living Room'] if grouped else [x.player_name],'state':'live'} for x in [a,b]}
        return c,a,b
    def test_group_transport_needs_explicit_scope(self):
        c,a,b=self.setup_controller(True)
        with self.assertRaises(ValueError):c.submit({'action':'play','room':'office'})
        a.play.assert_not_called();b.play.assert_not_called()
        c.apply({'action':'play','room':'office','scope':'room'})
        a.unjoin.assert_called_once();a.play.assert_called_once();b.play.assert_not_called()
    def test_current_group_controls_coordinator_without_regrouping(self):
        c,a,b=self.setup_controller(True);c.apply({'action':'pause','room':'office','scope':'group'})
        b.pause.assert_called_once();a.unjoin.assert_not_called()
    def test_topology_rechecked_at_execution(self):
        c,a,b=self.setup_controller(True)
        with self.assertRaises(ValueError):c.apply({'action':'pause','room':'office'})
        b.pause.assert_not_called()
    def test_volume_and_mute_are_room_local(self):
        c,a,b=self.setup_controller(True);c.apply({'action':'volume','room':'office','value':17});c.apply({'action':'mute','room':'office','value':True})
        self.assertEqual(a.volume,17);self.assertEqual(b.volume,45);self.assertTrue(a.mute);self.assertFalse(b.mute)
    def test_grouping_explicit_and_preserves_volume(self):
        c,a,b=self.setup_controller()
        with self.assertRaises(ValueError):c.submit({'action':'whole_house','room':'office'})
        c.apply({'action':'whole_house','room':'office','confirm':True})
        b.join.assert_called_once_with(a);self.assertEqual(b.volume,45);self.assertEqual(a.volume,23)
    def test_only_known_targets_and_saved_favorites(self):
        c,a,b=self.setup_controller()
        for data in [{'action':'play','room':'http://evil'}, {'action':'favorite','room':'office','favorite':'fabricated'}, {'action':'volume','room':'office','value':101}, {'action':'volume','room':'office','value':True}, {'action':'mute','room':'office','value':'false'}]:
            with self.assertRaises(ValueError):c.submit(data)
    def test_submission_does_not_touch_network_and_queue_is_bounded(self):
        c,a,b=self.setup_controller()
        for i in range(8):c.submit({'action':'volume','room':'office','value':i})
        self.assertEqual(a.volume,23)
        with self.assertRaises(ValueError):c.submit({'action':'play','room':'office'})
    def test_snapshot_exposes_no_stream_metadata_and_defaults_office(self):
        c,a,b=self.setup_controller();favorite=SimpleNamespace(title='Holly',item_id='known',reference=SimpleNamespace(resources=[SimpleNamespace(uri='SECRET STREAM')]))
        c.favorites={'known':favorite};data=c.snapshot();self.assertEqual(data['default_room'],'office');self.assertNotIn('SECRET',json.dumps(data));self.assertEqual(data['favorites'][0]['collection'],'Christmas')
    def test_failed_poll_retains_track_but_marks_unavailable(self):
        c,a,b=self.setup_controller();c.poll('office');a.get_current_track_info=Mock(side_effect=OSError());c.poll('office')
        self.assertEqual(c.rooms['office']['state'],'unavailable');self.assertEqual(c.rooms['office']['track']['title'],'Song')
    def test_returning_view_requires_fresh_playback_not_discovery_timestamp(self):
        import time
        c,a,b=self.setup_controller()
        c.rooms['office'].update({'updated':time.time(),'playback_updated':time.time()-60,'playback':'PLAYING'})
        c.next_poll=999999999999
        result=c.snapshot('office')
        row=next(x for x in result['rooms'] if x['id']=='office')
        self.assertEqual(row['state'],'refreshing')
        self.assertEqual(c.next_poll,0)
        self.assertEqual(c.rooms['office']['state'],'live')
        c.poll('office')
        fresh=next(x for x in c.snapshot('office')['rooms'] if x['id']=='office')
        self.assertEqual(fresh['state'],'live')
        self.assertGreater(fresh['playback_updated'],time.time()-2)
    def test_room_failure_is_not_misrepresented_as_refreshing(self):
        c,a,b=self.setup_controller();c.rooms['office']['state']='unavailable'
        row=next(x for x in c.snapshot('office')['rooms'] if x['id']=='office')
        self.assertEqual(row['state'],'unavailable')
    def test_stop_all_visits_each_coordinator_once_without_changing_groups_or_volumes(self):
        c,a,b=self.setup_controller(True);message=c.apply({'action':'stop_all'})
        b.stop.assert_called_once();a.stop.assert_not_called();a.unjoin.assert_not_called();b.join.assert_not_called()
        self.assertEqual((a.volume,b.volume),(23,45));self.assertIn('1 group',message)
    def test_stop_all_skips_tv_and_continues_after_failed_group(self):
        c,a,b=self.setup_controller();a.is_playing_tv=True;b.stop.side_effect=OSError('offline')
        with self.assertRaisesRegex(ValueError,'Could not reach: Living Room'):c.apply({'action':'stop_all'})
        a.stop.assert_not_called();b.stop.assert_called_once()
        a.is_playing_tv=False;b.stop.side_effect=None;c.apply({'action':'stop_all'});a.stop.assert_called_once()
    def test_stop_all_does_not_require_selecting_a_room(self):
        c,a,b=self.setup_controller();token=c.submit({'action':'stop_all'})
        self.assertEqual(c.results[token]['state'],'pending');a.stop.assert_not_called()
    def test_collections(self):
        self.assertEqual(collection('80s on 8'),"’80s");self.assertEqual(collection("70s/80s Holidays"),'Christmas');self.assertEqual(collection('Sonos Presents'),'All favorites')

class MusicHTTPTests(unittest.TestCase):
    def test_cross_origin_and_invalid_json_blocked(self):
        import server
        from io import BytesIO
        for origin,expected in [('https://evil.example',403),('http://localhost:8780',400)]:
            h=server.Handler.__new__(server.Handler);h.client_address=('127.0.0.1',100);h.path='/api/music';h.reply=Mock();h.headers={'Host':'localhost:8780','Origin':origin,'Content-Length':'2','Content-Type':'application/json'};h.rfile=BytesIO(b'xx');h.do_POST();self.assertEqual(h.reply.call_args.args[1],expected)
    def test_command_is_queued_with_accepted_status(self):
        import server
        from io import BytesIO
        h=server.Handler.__new__(server.Handler);h.client_address=('127.0.0.1',100);h.path='/api/music';h.reply=Mock();body=json.dumps({'action':'refresh'}).encode();h.headers={'Host':'localhost:8780','Origin':'http://localhost:8780','Content-Length':str(len(body)),'Content-Type':'application/json'};h.rfile=BytesIO(body);music=Mock();music.submit.return_value='job-1';h.server=SimpleNamespace(monitor=SimpleNamespace(music=music));h.do_POST();self.assertEqual(h.reply.call_args.args[1],202);music.submit.assert_called_once()
