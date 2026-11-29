# Optional kitchen display launcher

Add `music-link.css` and `music-link.js` to the existing kitchen static directory.
Load both from its index head, and put this anchor in the header before Settings:

```html
<a id="music-link" class="music-link"
   href="http://pidisplay1.local:8780/music.html?return=kitchen"
   accesskey="m" aria-label="Open Sonos music controls">
  Music <span aria-hidden="true">♫</span>
</a>
```

The link opens the existing shared page on demand, with no autoplay or rotation
changes. Keyboard Tab/Enter and trackpad work; a 44px target allows later touch use.
The script selects an enumerated return target: LAN kitchen hostname, local IP,
or localhost. The shared page labels its back link Kitchen display and preserves
that local origin for the kiosk. No arbitrary return URL or private admin tunnel
is accepted. The normal office link still returns to the office dashboard.

Back up the kitchen index before inserting the links; deploy only these static
assets and refresh the kiosk browser. No sensor/backend or boot URL change.
