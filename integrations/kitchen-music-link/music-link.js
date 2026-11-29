'use strict';
// Preserve local admin access on the kiosk when returning from the shared page.
{const link=document.getElementById('music-link');if(link){const host=location.hostname;const target=host==='127.0.0.1'?'kitchen-local':host==='localhost'?'kitchen-localhost':'kitchen';link.href='http://pidisplay1.local:8780/music.html?return='+target;}}
