VOICE RATING APP
No Google, GitHub or Streamlit account is needed. It runs on your laptop.

START
1. Unzip the whole folder first. Do not run it from inside the zip.
2. You need Python 3.11 or newer. If you do not have it, get it from
   https://www.python.org/downloads/ and on Windows tick "Add python.exe to PATH".
3. Windows: double-click START_WINDOWS.bat
   Mac: open Terminal, type  bash  and a space, drag START_MAC.command into the window, press Enter.
   The first start installs a few things and can take some minutes. You need internet.
4. The window shows the link to send on WhatsApp. It is also saved in WHATSAPP_LINK.txt.
   Your results page opens in your browser.

BEFORE YOU SEND THE LINK
Open it on your phone with mobile data, rate one page as "Test", and check your results page.
Then remove "Test" at the bottom of the results page.

WHILE PEOPLE RATE
- Keep the black window open, the laptop awake and online. Turn off sleep in the power settings.
- If you close it or restart, the link CHANGES. Start again and send the new link.
  All scores are kept, and raters continue where they stopped by using the same name.

YOUR SCORES
- results/TTS_ratings.xlsx has a Summary tab (models ranked) and a Ratings tab (every score).
  It updates after every page a rater saves. If it is open in Excel it cannot update, so close it.
- results/ratings.db is the master copy. Do not delete the results folder.
- Do not share the results page with raters before all have finished. It shows the model names.

ABOUT THE LINK
It is made by Cloudflare's free Quick Tunnel tool (cloudflared), which the start file downloads.
Anyone who has the full link can open the app and hear the voice, so send it only to your raters.
