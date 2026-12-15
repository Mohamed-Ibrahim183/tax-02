async ({transport, input, wav, lang, session}) => {
  let start = performance.now();
  let firstText = null;
  let firstAudio = null;
  let playback = null;
  let transcript = null;
  let serverTimings = {};
  let reply;
  let error;
  const send = body => fetch(transport === "chat" ? "/api/chat" : "/api/voice/turn", {
    method: "POST", body, headers: transport === "chat" ? {"Content-Type": "application/json"} : {}
  });
  const elapsed = () => performance.now() - start;
  const play = item => {
    if (item.type !== "audio" || playback) return;
    firstAudio = elapsed();
    playback = new Promise(resolve => {
      const audio = new Audio("data:audio/wav;base64," + item.data);
      const deadline = setTimeout(() => { audio.pause(); resolve(null); }, 4000);
      audio.onplaying = () => { clearTimeout(deadline); audio.pause(); resolve(elapsed()); };
      audio.onerror = () => { clearTimeout(deadline); resolve(null); };
      audio.play().catch(() => { clearTimeout(deadline); resolve(null); });
    });
  };
  if (transport === "chat") {
    start = performance.now();
    const response = await send(JSON.stringify({message: input, lang, session_id: session}));
    reply = await response.json();
    if (response.ok) firstText = elapsed();
    else error = "http_" + response.status;
  } else {
    const bytes = Uint8Array.from(atob(wav), c => c.charCodeAt(0));
    if (transport === "http_voice") {
      const body = new FormData();
      body.append("file", new Blob([bytes], {type: "audio/wav"}), "benchmark.wav");
      body.append("lang", lang);
      if (session) body.append("session_id", session);
      start = performance.now();
      const response = await send(body);
      const data = await response.json();
      reply = data.response;
      transcript = data.transcript;
      if (reply) firstText = elapsed();
      else error = data.no_speech ? "no_speech" : "http_" + response.status;
      serverTimings = data.timings || {};
      (data.items || []).forEach(play);
    } else {
      const socket = new WebSocket(location.origin.replace(/^http/, "ws") + "/api/voice/ws");
      try {
        await new Promise((resolve, reject) => {
          const deadline = setTimeout(() => reject(new Error("voice_timeout")), 90000);
          socket.onerror = () => { clearTimeout(deadline); reject(new Error("websocket_failed")); };
          socket.onclose = () => { clearTimeout(deadline); reject(new Error("websocket_closed")); };
          socket.onmessage = ({data}) => {
            const event = JSON.parse(data);
            if (event.type === "ready") {
              socket.send(JSON.stringify({type: "start", lang, session_id: session, mime: "audio/wav"}));
              start = performance.now();
              socket.send(bytes);
              socket.send(JSON.stringify({type: "end"}));
            } else if (event.type === "transcript") transcript = event;
            else if (event.type === "delta" && firstText === null) firstText = elapsed();
            else if (event.type === "answer") reply = event.response;
            else if (event.type === "audio") play(event);
            else if (event.type === "error" || event.type === "no_speech") error = event.error || event.type;
            else if (event.type === "turn_end") {
              serverTimings = event.timings;
              clearTimeout(deadline);
              resolve();
            }
          };
        });
      } catch (failure) {
        error = failure.message;
      } finally {
        socket.close();
      }
    }
  }
  const total = elapsed();
  return {reply, error, transcript: transcript?.text, server_timings: serverTimings,
           first_text_ms: firstText, first_audio_ms: firstAudio, first_playback_ms: await playback, total_ms: total};
}
