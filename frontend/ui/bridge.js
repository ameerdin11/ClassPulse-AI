// Streamlit component protocol. The browser passes decisions, never service credentials.
const bridge = (() => {
  const requests = new Map();
  const send = (type, fields) =>
    parent.postMessage({ isStreamlitMessage: true, type, ...fields }, location.origin);
  function start(init) {
    let mounted = false;
    window.addEventListener("message", (event) => {
      if (
        event.source !== parent ||
        event.origin !== location.origin ||
        event.data?.type !== "streamlit:render"
      )
        return;
      const { config, response } = event.data.args;
      bridge.online = config.online;
      if (!mounted) {
        mounted = true;
        init(config);
      }
      if (!response || !requests.has(response.id)) return;
      const { resolve, reject } = requests.get(response.id);
      requests.delete(response.id);
      if (response.error) reject(new Error(response.error));
      else resolve(response.data);
    });
    send("streamlit:componentReady", { apiVersion: 1 });
  }
  function encodeFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () =>
        resolve({ name: file.name, type: file.type, content: reader.result.split(",")[1] });
      reader.onerror = () => reject(new Error("The selected file could not be read."));
      reader.readAsDataURL(file);
    });
  }
  async function call(action, payload) {
    const id = uid();
    if (action === "analyze") payload = { ...payload, file: await encodeFile(payload.file) };
    const data = await new Promise((resolve, reject) => {
      requests.set(id, { resolve, reject });
      send("streamlit:setComponentValue", { dataType: "json", value: { id, action, payload } });
    });
    return data;
  }
  return { start, call };
})();
