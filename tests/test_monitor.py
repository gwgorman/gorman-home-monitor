import os,sys,tempfile,threading,time,unittest
from pathlib import Path
from types import SimpleNamespace
scratch=tempfile.TemporaryDirectory()
os.environ['HOME_MONITOR_CONFIG']=scratch.name
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server

class MonitorTests(unittest.TestCase):
    def test_expired_alerts_removed_and_radar_bytes_not_exposed(self):
        m=server.Monitor.__new__(server.Monitor);m.lock=threading.RLock();m.meross=SimpleNamespace(snapshot=lambda:{})
        m.sources={'alerts':{'state':'live','data':[{'expires':time.time()-2},{'expires':time.time()+60}]}}
        m.station=SimpleNamespace(snapshot=lambda:{})
        m.space=SimpleNamespace(snapshot=lambda:{})
        m.flights=SimpleNamespace(snapshot=lambda:{'weather':{'updated':42,'tiles':{(11,12):b'PNG DATA'}}})
        snapshot=m.snapshot()
        self.assertEqual(len(snapshot['alerts']['data']),1)
        self.assertEqual(snapshot['flights']['weather']['tiles'][0]['url'],'/radar/11/12.png?v=42')
        import json
        json.dumps(snapshot)
        self.assertEqual(len(m.sources['alerts']['data']),2)

    def test_private_network_restriction(self):
        from unittest.mock import Mock
        h=server.Handler.__new__(server.Handler);h.client_address=('8.8.8.8',100);h.reply=Mock()
        h.do_GET();self.assertEqual(h.reply.call_args.args[1],403)

    def test_unapproved_host_rejected_even_from_lan(self):
        from unittest.mock import Mock
        import ipaddress
        server.LAN=ipaddress.ip_network('198.51.100.0/24')
        h=server.Handler.__new__(server.Handler);h.client_address=('198.51.100.20',100);h.headers={'Host':'evil.example:8780'};h.reply=Mock()
        h.do_GET();self.assertEqual(h.reply.call_args.args[1],403)

    def test_flag_graphics_are_served_as_svg_without_allowing_path_escape(self):
        from unittest.mock import Mock
        h=server.Handler.__new__(server.Handler);h.client_address=('127.0.0.1',100)
        h.headers={'Host':next(iter(server.HOSTS))};h.reply=Mock();h.path='/flags/us.svg'
        h.do_GET();self.assertEqual(h.reply.call_args.args[1:],(200,'image/svg+xml'))
        self.assertIn(b'<svg',h.reply.call_args.args[0])
        h.path='/flags/../../server.py';h.do_GET()
        self.assertEqual(h.reply.call_args.args[1],404)

    def test_station_starts_only_local_weather_system_and_water_workers(self):
        from unittest.mock import patch
        import office_telemetry
        collector=office_telemetry.TelemetryService()
        with patch.object(office_telemetry.threading,'Thread') as thread:
            collector.start()
        targets={call.kwargs['target'].__name__ for call in thread.call_args_list}
        self.assertEqual(targets,{'_system_loop','_weather_loop','_usgs_loop'})

    def test_rapid_wind_does_not_refresh_temperature_age(self):
        import office_telemetry
        c=office_telemetry.TelemetryService()
        observed=int(time.time())
        observation=[observed,0,1,2,90,3,1000,20,50,100,1,50,0,0,0,0,2.8,1]
        c._handle_weather({'type':'obs_st','obs':[observation]})
        c._handle_weather({'type':'rapid_wind','ob':[observed+100,5,180]})
        w=c.snapshot()['weather']
        self.assertEqual(w['temperature_observed'],observed)
        self.assertEqual(w['wind_mps'],5)

    def test_inventory_keeps_report_ages_and_rejects_invalid_battery(self):
        import importlib.util
        path=Path(__file__).resolve().parents[1]/'integrations'/'house_inventory.py'
        spec=importlib.util.spec_from_file_location('house_inventory',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        payload={'components':{'main':{'battery':{'battery':{'value':0,'unit':'%','timestamp':'2026-01-01T00:00:00Z'}},'temperatureMeasurement':{'temperature':{'value':float('nan'),'unit':'F'}}}}}
        rows=module.summarize({'label':'Test sensor'},payload)
        self.assertEqual(rows[0]['battery'],0)
        self.assertGreater(rows[0]['battery_at'],0)
        self.assertNotIn('temperature',rows[0])
        payload['components']['main']['battery']['battery']['unit']='V'
        self.assertFalse(any('battery' in r for r in module.summarize({'label':'Test'},payload)))

    def test_audio_inventory_only_exposes_display_metadata(self):
        import importlib.util
        path=Path(__file__).resolve().parents[1]/'integrations'/'house_inventory.py'
        spec=importlib.util.spec_from_file_location('audio_inventory',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        payload={'components':{'main':{'mediaPlayback':{'playbackStatus':{'value':'playing'}},'audioTrackData':{'audioTrackData':{'value':{'title':'Song','artist':'Artist','mediaSource':'Radio','privateUrl':'not for display'}}}}}}
        row=module.summarize({'label':'Audio'},payload)[0]
        self.assertEqual(row['playbackStatus'],'playing')
        self.assertEqual(row['audioTrackData'],{'title':'Song','artist':'Artist','mediaSource':'Radio'})

    def test_failed_source_retries_promptly_without_erasing_previous_data(self):
        from unittest.mock import Mock
        m=server.Monitor.__new__(server.Monitor);m.lock=threading.RLock()
        m.sources={'forecast':{'state':'live','updated':123,'data':{'previous':True}}}
        m.stop=Mock();m.stop.is_set.side_effect=[False,True]
        m.worker('forecast',600,Mock(side_effect=OSError('network not ready')))
        self.assertEqual(m.stop.wait.call_count,1)
        self.assertGreaterEqual(m.stop.wait.call_args.args[0],59)
        self.assertEqual(m.sources['forecast']['state'],'unavailable')
        self.assertEqual(m.sources['forecast']['updated'],123)
        self.assertEqual(m.sources['forecast']['data'],{'previous':True})

    def test_pressure_history_survives_restart_without_retaining_bad_or_expired_values(self):
        import office_telemetry,json
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'history.json';now=time.time()
            path.write_text(json.dumps([{'time':now-90000,'pressure_mb':990},{'time':now-120,'pressure_mb':991},{'time':now-60,'pressure_mb':None}]))
            first=office_telemetry.TelemetryService(history_path=path)
            first._record_pressure(now,992)
            first._record_pressure(now,992.5)
            second=office_telemetry.TelemetryService(history_path=path)
            rows=second.snapshot()['weather_history']
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[-1]['pressure_mb'],992.5)
            self.assertEqual(path.stat().st_mode&0o777,0o600)

class LightningTimestampTests(unittest.TestCase):
    def test_truncated_strike_time_is_rejected_not_invented(self):
        from unittest.mock import patch
        import office_telemetry
        collector=office_telemetry.TelemetryService()
        now=1793918400
        with patch.object(office_telemetry.time,'time',return_value=now):
            collector._handle_weather({'type':'evt_strike','evt':[1793918,5,1]})
        weather=collector.snapshot()['weather']
        self.assertNotIn('last_lightning',weather)
        self.assertNotIn('last_close_lightning',weather)
        self.assertEqual(collector.snapshot()['weatherflow']['rejected_lightning_event']['timestamp'],1793918)
    def test_valid_strike_time_is_preserved(self):
        from unittest.mock import patch
        import office_telemetry
        collector=office_telemetry.TelemetryService()
        now=1793918400
        with patch.object(office_telemetry.time,'time',return_value=now):
            collector._handle_weather({'type':'evt_strike','evt':[now-120,5,1]})
        weather=collector.snapshot()['weather']
        self.assertEqual(weather['last_lightning'],now-120)
        self.assertEqual(weather['last_lightning_time_source'],'detected')

    def test_invalid_observation_cannot_create_lightning_count(self):
        import office_telemetry
        collector=office_telemetry.TelemetryService()
        collector._handle_weather({'type':'obs_st','obs':[[1793918,0,1,2,90,3,1000,20,50,100,1,50,0,0,5,1,2.8,1]]})
        self.assertNotIn('lightning_5m',collector.snapshot()['weather'])
