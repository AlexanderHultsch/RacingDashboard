/* Radio (radio.html, and the RADIO card on the DASH): Spotify on the gaming PC. Load after rd.js.
 *
 *   <div class="radio-view"> with a [data-radio="switch"] button (.sw-text inside), .radio-song (.title, .artist,
 *   .state) and buttons [data-radio="play_pause" | "next" | "previous" | "volume_up" | "volume_down"] </div>
 *
 * RD.radioView(el) wires such a block: the buttons send POST /api/radio {action}; the frame fields radio_on,
 * radio_app, radio_playing, radio_artist, radio_song (core/radio.py) set the classes on (switch on), off,
 * playing, norun (Spotify not running or not on Windows) and the texts. Off: only the switch.
 */
(function () {
  "use strict";

  const ICON = {
    play: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4v16l13-8z"/></svg>',
    pause: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4h4.5v16H6z M13.5 4H18v16h-4.5z"/></svg>',
    previous: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 5h2.5v14H6z M20 5v14L9.5 12z"/></svg>',
    next: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15.5 5H18v14h-2.5z M4 5v14l10.5-7z"/></svg>',
  };

  function send(action) {
    return fetch("/api/radio", { method: "POST", body: JSON.stringify({ action }) })
      .then((r) => r.json())
      .then((reply) => { if (reply.error) RD.toast(reply.error); return reply; })
      .catch(() => RD.toast("no connection to the PC"));
  }

  RD.radioView = function (el) {
    const $ = (sel) => el.querySelector(sel);
    const sw = $('[data-radio="switch"]'), main = $('[data-radio="play_pause"]');
    const prev = $('[data-radio="previous"]'), next = $('[data-radio="next"]');
    if (prev) prev.innerHTML = ICON.previous;
    if (next) next.innerHTML = ICON.next;
    let on = false, playing = null;
    const short = el.classList.contains("card");          // the DASH card: just ON / OFF beside the switch
    el.querySelectorAll("[data-radio]").forEach((b) => {
      b.addEventListener("click", () => {
        if (b.disabled) return;
        const action = b.dataset.radio === "switch" ? (on ? "off" : "on") : b.dataset.radio;
        b.classList.add("pressed");
        setTimeout(() => b.classList.remove("pressed"), 150);
        send(action);
      });
    });
    const text = (sel, value) => { const node = $(sel); if (node && node.textContent !== value) node.textContent = value; };

    return function update(f) {
      const lost = !!(RD.lost || RD.badData);
      on = !!f.radio_on;
      playing = f.radio_playing;
      const running = f.radio_app === "running";
      el.classList.toggle("on", on);
      el.classList.toggle("off", !on);
      el.classList.toggle("playing", on && running && playing === true);
      el.classList.toggle("norun", on && !running);
      text(".sw-text", on ? (short ? "ON" : "ON · PLAYS WITH THE IGNITION") : "OFF");
      if (!running) {
        text(".title", f.radio_app === "unavailable" ? "RADIO ON WINDOWS ONLY" : "SPOTIFY NOT RUNNING");
        text(".artist", f.radio_app === "unavailable" ? "" : "start Spotify on the PC");
        text(".state", "");
      } else {
        text(".title", f.radio_song || "Spotify");
        text(".artist", f.radio_artist || "");
        const engineOff = f.engine_running === false || (f.engine_running == null && (f.rpm || 0) <= 200);
        const vol = typeof f.radio_volume === "number" ? " · VOL " + f.radio_volume + " %" : "";   // Spotify's own volume
        text(".state", (playing ? "PLAYING" : engineOff ? "PAUSED · ENGINE OFF" : "PAUSED") + vol);
      }
      const html = playing ? ICON.pause : ICON.play;
      if (main && main._icon !== html) { main._icon = html; main.innerHTML = html; }
      el.querySelectorAll("[data-radio]").forEach((b) => {
        b.disabled = lost || (b.dataset.radio !== "switch" && (!on || !running));
      });
      if (sw) sw.setAttribute("aria-pressed", on ? "true" : "false");
    };
  };

  RD.widgetInits.push([".rd-radio", (el) => {
    const update = RD.radioView(el);
    update({});
    RD.listeners.push(update);
  }]);
})();
